from supabase import create_client, Client
from config import SUPABASE_URL, SUPABASE_KEY


def get_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise ValueError("Missing SUPABASE_URL or SUPABASE_KEY in .env")
    return create_client(SUPABASE_URL, SUPABASE_KEY)


def upsert_page(page_record: dict) -> dict:
    client = get_client()
    response = (
        client.table("pages")
        .upsert(page_record, on_conflict="url")
        .execute()
    )
    return response.data[0] if response.data else {}


def get_pages_by_domain(domain: str) -> list[dict]:
    client = get_client()
    response = (
        client.table("pages")
        .select("*")
        .eq("domain", domain)
        .eq("status_code", 200)
        .execute()
    )
    return response.data or []


def update_page_embedding(page_id: int, embedding: list[float]) -> None:
    client = get_client()
    client.table("pages").update({"embedding": embedding}).eq("page_id", page_id).execute()


def find_similar_pages(
    query_embedding: list[float],
    source_id: int,
    domain: str,
    threshold: float = 0.72,
    count: int = 5,
) -> list[dict]:
    client = get_client()
    response = client.rpc(
        "match_pages",
        {
            "query_embedding": query_embedding,
            "source_id": source_id,
            "target_domain": domain,
            "match_threshold": threshold,
            "match_count": count,
        },
    ).execute()
    return response.data or []


def upsert_opportunity(opp_record: dict) -> dict:
    client = get_client()
    response = (
        client.table("link_opportunities")
        .upsert(opp_record, on_conflict="source_page_id,destination_page_id")
        .execute()
    )
    return response.data[0] if response.data else {}
def get_existing_opportunity_pairs() -> set[tuple[int, int]]:
    """Return all (source_page_id, destination_page_id) pairs already in Supabase."""
    client = get_client()
    response = (
        client.table("link_opportunities")
        .select("source_page_id, destination_page_id")
        .execute()
    )
    return {
        (row["source_page_id"], row["destination_page_id"])
        for row in (response.data or [])
    }