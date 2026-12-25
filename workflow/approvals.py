from database.operations import get_client


def get_opportunities(
    domain: str | None = None,
    status: str | None = None,
    priority: str | None = None,
) -> list[dict]:
    """Fetch link opportunities enriched with source & destination URLs."""
    client = get_client()

    # Load page metadata for readable URLs and titles
    pages_resp = (
        client.table("pages")
        .select("page_id, domain, url, title")
        .limit(10000)
        .execute()
    )
    pages_by_id = {p["page_id"]: p for p in (pages_resp.data or [])}

    # Load opportunities sorted by highest relevance score first
    query = (
        client.table("link_opportunities")
        .select("*")
        .order("relevance_score", desc=True)
        .limit(10000)
    )
    if status and status != "All":
        query = query.eq("approval_status", status)
    if priority and priority != "All":
        query = query.eq("priority", priority)

    opps_resp = query.execute()

    enriched = []
    for opp in (opps_resp.data or []):
        src = pages_by_id.get(opp["source_page_id"], {})
        dst = pages_by_id.get(opp["destination_page_id"], {})
        opp_domain = src.get("domain", "")

        if domain and domain != "All" and opp_domain != domain:
            continue

        enriched.append(
            {
                **opp,
                "domain": opp_domain,
                "source_url": src.get("url", ""),
                "source_title": src.get("title", ""),
                "destination_url": dst.get("url", ""),
                "destination_title": dst.get("title", ""),
            }
        )

    return enriched


def update_opportunity_status(
    source_page_id: int,
    destination_page_id: int,
    approval_status: str,
    suggested_anchor: str | None = None,
) -> dict:
    """Update approval status (and optional edited anchor) in Supabase."""
    payload = {"approval_status": approval_status}
    if suggested_anchor is not None and suggested_anchor.strip():
        payload["suggested_anchor"] = suggested_anchor.strip()

    resp = (
        get_client()
        .table("link_opportunities")
        .update(payload)
        .eq("source_page_id", source_page_id)
        .eq("destination_page_id", destination_page_id)
        .execute()
    )
    return resp.data[0] if resp.data else {}


if __name__ == "__main__":
    opps = get_opportunities(domain="saleshandy.com")
    print(f"Loaded {len(opps)} opportunities for saleshandy.com.\n")
    for opp in opps[:3]:
        print(
            f"[{opp['priority']} | {opp['relevance_score']}] "
            f"{opp['source_url']} -> {opp['destination_url']}"
        )
        print(f"  Anchor: '{opp['suggested_anchor']}' | Status: {opp['approval_status']}\n")