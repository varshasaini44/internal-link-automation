from collections import Counter
from database.operations import get_client
from workflow.verification import normalize_url


def fetch_crawled_pages(domain: str | None = None) -> list[dict]:
    """Fetch crawled pages from Supabase, optionally filtered by domain."""
    query = get_client().table("pages").select("*")
    if domain and domain != "All":
        query = query.eq("domain", domain)
    resp = query.execute()
    return resp.data or []


def _extract_outbound_links(page: dict) -> list[str] | None:
    """Safely detect an outbound internal-links list if stored on the pages row."""
    for col in ("internal_links", "outbound_links", "outlinks", "links", "existing_links"):
        val = page.get(col)
        if isinstance(val, list):
            return [str(u) for u in val if u]
    return None


def compute_link_equity(pages: list[dict], opportunities: list[dict]) -> dict:
    """Compute orphan pages, link-equity counts, hubs, and implementation stats."""
    opp_in_total = Counter()
    opp_in_approved = Counter()
    opp_in_live = Counter()
    opp_out_total = Counter()

    for opp in opportunities:
        src_norm = normalize_url(opp.get("source_url", ""))
        dst_norm = normalize_url(opp.get("destination_url", ""))
        status = opp.get("approval_status", "Pending")
        impl = opp.get("implementation_status", "Not Checked")

        if src_norm:
            opp_out_total[src_norm] += 1
        if dst_norm:
            opp_in_total[dst_norm] += 1
            if status == "Approved":
                opp_in_approved[dst_norm] += 1
            if impl == "Implemented":
                opp_in_live[dst_norm] += 1

    # Check whether the `pages` table stores crawled outbound link lists
    live_in_counts = Counter()
    live_out_counts = Counter()
    has_live_graph = False

    for p in pages:
        src_norm = normalize_url(p.get("url", ""))
        out_links = _extract_outbound_links(p)
        if out_links is not None:
            has_live_graph = True
            unique_targets = {
                normalize_url(link) for link in out_links if normalize_url(link) != src_norm
            }
            live_out_counts[src_norm] = len(unique_targets)
            for target in unique_targets:
                live_in_counts[target] += 1

    page_rows = []
    for p in pages:
        url = p.get("url", "")
        norm = normalize_url(url)
        live_in = live_in_counts.get(norm, 0) if has_live_graph else None
        live_out = live_out_counts.get(norm, 0) if has_live_graph else None
        rec_in = opp_in_total.get(norm, 0)
        app_in = opp_in_approved.get(norm, 0)
        imp_in = opp_in_live.get(norm, 0)
        rec_out = opp_out_total.get(norm, 0)

        # Orphan definition: 0 live internal inlinks (if graph exists) or 0 live/implemented inlinks
        is_orphan = (live_in == 0) if has_live_graph else (imp_in == 0 and app_in == 0)

        page_rows.append(
            {
                "URL": url,
                "Domain": p.get("domain", ""),
                "Title": (p.get("title") or "")[:70],
                "Live Inlinks": live_in if has_live_graph else imp_in,
                "Live Outlinks": live_out if has_live_graph else 0,
                "AI Inlink Opps": rec_in,
                "Approved Inlinks": app_in,
                "AI Outlink Opps": rec_out,
                "Orphan": is_orphan,
            }
        )

    orphan_rows = [r for r in page_rows if r["Orphan"]]
    rescuable_orphans = [r for r in orphan_rows if r["AI Inlink Opps"] > 0]

    return {
        "has_live_graph": has_live_graph,
        "total_pages": len(page_rows),
        "orphan_count": len(orphan_rows),
        "rescuable_orphan_count": len(rescuable_orphans),
        "page_rows": page_rows,
        "orphan_rows": orphan_rows,
    }