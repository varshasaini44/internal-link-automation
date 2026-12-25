import argparse
import time
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from database.operations import get_client
from workflow.approvals import get_opportunities

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    )
}


def normalize_url(url: str) -> str:
    """Normalize URL for reliable comparison (ignore www, trailing slash, fragment)."""
    parsed = urlparse((url or "").strip())
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    return f"{host}{path}"


def fetch_live_links(source_url: str, timeout: int = 20) -> dict[str, list[str]]:
    """Fetch a live page and return {normalized_target_url: [anchor_texts]}."""
    resp = requests.get(source_url, headers=REQUEST_HEADERS, timeout=timeout)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "lxml")

    # Prioritize main body content, falling back to full page if needed
    body = soup.find("main") or soup.find("article") or soup.body or soup
    links_map: dict[str, list[str]] = defaultdict(list)

    for tag in body.find_all("a", href=True):
        href = (tag.get("href") or "").strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue

        absolute_url = urljoin(source_url, href)
        norm = normalize_url(absolute_url)
        anchor_text = " ".join(tag.get_text(separator=" ").split())
        links_map[norm].append(anchor_text)

    return links_map


def update_verification_status(
    source_page_id: int,
    destination_page_id: int,
    implementation_status: str,
) -> None:
    """Save verification result and UTC timestamp to Supabase."""
    now_iso = datetime.now(timezone.utc).isoformat()
    (
        get_client()
        .table("link_opportunities")
        .update(
            {
                "implementation_status": implementation_status,
                "verified_at": now_iso,
            }
        )
        .eq("source_page_id", source_page_id)
        .eq("destination_page_id", destination_page_id)
        .execute()
    )


def verify_approved_links(domain: str | None = None, delay: float = 1.0) -> dict:
    """Re-crawl all Approved source pages and verify whether destination links are live."""
    approved = get_opportunities(domain=domain, status="Approved")

    if not approved:
        print("No Approved opportunities found to verify.")
        return {"total": 0, "implemented": 0, "missing": 0, "errors": 0}

    # Group by source_url so each page is only crawled once
    grouped: dict[str, list[dict]] = defaultdict(list)
    for opp in approved:
        grouped[opp["source_url"]].append(opp)

    print(
        f"\nVerifying {len(approved)} approved link(s) across "
        f"{len(grouped)} unique source page(s)...\n"
    )

    implemented = 0
    missing = 0
    errors = 0

    for idx, (source_url, opps) in enumerate(grouped.items(), start=1):
        print(f"[{idx}/{len(grouped)}] Crawling: {source_url}")
        try:
            live_links = fetch_live_links(source_url)
        except Exception as exc:
            print(f"  [FETCH ERROR] {exc}\n")
            for opp in opps:
                update_verification_status(
                    opp["source_page_id"],
                    opp["destination_page_id"],
                    "Fetch Error",
                )
                errors += 1
            time.sleep(delay)
            continue

        for opp in opps:
            dest_url = opp["destination_url"]
            expected_anchor = opp.get("suggested_anchor", "")
            norm_dest = normalize_url(dest_url)

            if norm_dest in live_links:
                status = "Implemented"
                implemented += 1
                found_anchors = [a for a in live_links[norm_dest] if a]
                anchor_preview = found_anchors[0] if found_anchors else "(no anchor text)"
                print(
                    f"  [IMPLEMENTED] -> {dest_url}\n"
                    f"     Expected anchor: '{expected_anchor}' | Live anchor: '{anchor_preview}'"
                )
            else:
                status = "Missing"
                missing += 1
                print(
                    f"  [MISSING]     -> {dest_url} "
                    f"(Suggested anchor: '{expected_anchor}')"
                )

            update_verification_status(
                opp["source_page_id"],
                opp["destination_page_id"],
                status,
            )

        print()
        time.sleep(delay)

    print("========== VERIFICATION SUMMARY ==========")
    print(f"Approved links checked: {len(approved)}")
    print(f"Implemented (Live):     {implemented}")
    print(f"Missing (Not yet live): {missing}")
    print(f"Fetch Errors:           {errors}")
    print("==========================================")

    return {
        "total": len(approved),
        "implemented": implemented,
        "missing": missing,
        "errors": errors,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Verify whether approved internal links are live on source pages."
    )
    parser.add_argument(
        "domain",
        nargs="?",
        default=None,
        help="Optional domain filter (e.g. saleshandy.com). Omit to check all domains.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Delay in seconds between live page requests.",
    )
    args = parser.parse_args()
    verify_approved_links(domain=args.domain, delay=args.delay)