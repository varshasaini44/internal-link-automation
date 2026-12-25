import json
import sys
from config import SIMILARITY_THRESHOLD, TOP_K_CANDIDATES
from database.operations import find_similar_pages, get_pages_by_domain


def _parse_embedding(raw) -> list[float] | None:
    if raw is None:
        return None
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        return json.loads(raw)
    return None


def find_candidate_pairs(
    domain: str,
    threshold: float = SIMILARITY_THRESHOLD,
    top_k: int = TOP_K_CANDIDATES,
) -> list[dict]:
    """Return unlinked (source, destination, similarity) pairs above threshold."""
    pages = get_pages_by_domain(domain)
    pages_by_id = {p["page_id"]: p for p in pages}
    candidates = []

    for source in pages:
        embedding = _parse_embedding(source.get("embedding"))
        if not embedding or not source.get("paragraphs"):
            continue

        existing_targets = {
            link.get("url")
            for link in (source.get("existing_links") or [])
            if link.get("url")
        }

        matches = find_similar_pages(
            query_embedding=embedding,
            source_id=source["page_id"],
            domain=domain,
            threshold=threshold,
            count=top_k,
        )

        for match in matches:
            dest_url = match["url"]
            # Skip if source already links to this destination in the body
            if dest_url in existing_targets:
                continue

            dest_page = pages_by_id.get(match["page_id"])
            if not dest_page:
                continue

            candidates.append(
                {
                    "source": source,
                    "destination": dest_page,
                    "similarity": float(match["similarity"]),
                }
            )

    # Sort highest semantic similarity first
    candidates.sort(key=lambda c: c["similarity"], reverse=True)
    return candidates


if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) >= 2 else "saleshandy.com"
    pairs = find_candidate_pairs(domain)
    print(f"Found {len(pairs)} unlinked similar page pairs for {domain}.\n")
    for idx, pair in enumerate(pairs[:10], start=1):
        print(
            f"{idx}. [{pair['similarity']:.2f}] "
            f"{pair['source']['url']}  -->  {pair['destination']['url']}"
        )