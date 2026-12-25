from datetime import datetime, timezone
from urllib.parse import urlparse
import requests
import trafilatura
from bs4 import BeautifulSoup

from config import USER_AGENT
from crawler.links import extract_body_internal_links, normalize_url


def extract_page(url: str, target_domain: str) -> dict | None:
    """Fetch a single URL, validate indexability, and extract content + body links."""
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=15,
            allow_redirects=True,
        )
    except requests.RequestException as exc:
        print(f"  [SKIP] Request failed for {url}: {exc}")
        return None

    # Skip non-200 or non-HTML responses
    content_type = resp.headers.get("Content-Type", "").lower()
    if resp.status_code != 200 or "text/html" not in content_type:
        print(f"  [SKIP] Status {resp.status_code} or non-HTML: {url}")
        return None

    final_url = normalize_url(resp.url)
    if not final_url:
        return None

    soup = BeautifulSoup(resp.text, "lxml")

    # Skip noindex pages
    meta_robots = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "robots"})
    if meta_robots and "noindex" in (meta_robots.get("content") or "").lower():
        print(f"  [SKIP] noindex page: {final_url}")
        return None

    # Check canonical URL — skip duplicate non-canonical pages
    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in v})
    canonical_url = (
        normalize_url(canonical_tag.get("href"), base_url=final_url)
        if canonical_tag and canonical_tag.get("href")
        else final_url
    )
    if canonical_url and canonical_url != final_url:
        print(f"  [SKIP] Non-canonical ({final_url} -> {canonical_url})")
        return None

    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    h1_tag = soup.find("h1")
    h1 = h1_tag.get_text(" ", strip=True) if h1_tag else ""
    h2s = [h.get_text(" ", strip=True) for h in soup.find_all("h2") if h.get_text(strip=True)]

    # Use trafilatura to cleanly extract main body text without nav/footer boilerplate
    main_text = trafilatura.extract(resp.text, include_comments=False, include_tables=False) or ""

    # Build clean indexed paragraphs (>= 40 chars) for Week 2 grounded LLM placement
    paragraphs = [
        p.strip()
        for p in main_text.split("\n")
        if len(p.strip()) >= 40
    ]

    if len(main_text.strip()) < 100:
        print(f"  [SKIP] Thin/empty content: {final_url}")
        return None

    existing_links = extract_body_internal_links(resp.text, final_url, target_domain)

    return {
        "domain": target_domain,
        "url": final_url,
        "canonical_url": canonical_url,
        "title": title,
        "h1": h1,
        "h2s": h2s,
        "content": main_text,
        "paragraphs": paragraphs,
        "existing_links": existing_links,
        "status_code": resp.status_code,
        "last_crawled": datetime.now(timezone.utc).isoformat(),
    }