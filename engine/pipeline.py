
import argparse
import time

from database.operations import get_client, upsert_opportunity
from engine.matching import find_candidate_pairs
from engine.recommendations import generate_contextual_suggestion
from engine.scoring import calculate_opportunity_score


def get_existing_pairs():
    """Load existing pairs to avoid overwriting reviewed opportunities."""
    response = (
        get_client()
        .table("link_opportunities")
        .select("source_page_id,destination_page_id")
        .limit(10000)
        .execute()
    )

    return {
        (row["source_page_id"], row["destination_page_id"])
        for row in (response.data or [])
    }


def generate_opportunities(
    domain: str,
    limit: int = 10,
    threshold: float = None,
):
    print(f"\nStarting opportunity generation for {domain}")

    # Step 1: Find semantic matches
    if threshold is None:
        candidates = find_candidate_pairs(domain)
    else:
        candidates = find_candidate_pairs(domain, threshold=threshold)

    print(f"Found {len(candidates)} candidate pairs.")

    if not candidates:
        print("No candidate pairs found.")
        return

    # Step 2: Protect existing opportunities
    existing_pairs = get_existing_pairs()

    candidates = [
        pair for pair in candidates
        if (
            pair["source"]["page_id"],
            pair["destination"]["page_id"],
        ) not in existing_pairs
    ]

    print(f"New pairs available: {len(candidates)}")

    if limit > 0:
        candidates = candidates[:limit]

    print(f"Processing {len(candidates)} pairs.\n")

    saved = 0
    rejected = 0
    failed = 0

    # Step 3: Generate and validate contextual recommendations
    for index, pair in enumerate(candidates, start=1):
        source = pair["source"]
        destination = pair["destination"]
        similarity = pair["similarity"]

        print(f"[{index}/{len(candidates)}]")
        print(f"Source: {source['url']}")
        print(f"Destination: {destination['url']}")

        try:
            recommendation = generate_contextual_suggestion(
                source,
                destination,
            )

            if not recommendation.get("suitable"):
                rejected += 1
                print("  [SKIPPED] No suitable contextual link.\n")
                continue

            # Step 4: Calculate opportunity score
            score, priority = calculate_opportunity_score(
                similarity,
                recommendation,
                destination,
            )

            # Step 5: Prepare database record
            opportunity = {
                "source_page_id": source["page_id"],
                "destination_page_id": destination["page_id"],
                "paragraph_index": recommendation["paragraph_index"],
                "suggested_anchor": recommendation["suggested_anchor"],
                "suggested_sentence": recommendation["suggested_sentence"],
                "reason": recommendation["reason"],
                "semantic_score": round(similarity, 4),
"relevance_score": round(score, 2),
                "priority": priority,
                "approval_status": "Pending",
            }

            # Step 6: Save to Supabase
            upsert_opportunity(opportunity)

            saved += 1

            print(
                f"  [SAVED] Score: {score} | "
                f"Priority: {priority} | "
                f"Anchor: {recommendation['suggested_anchor']}\n"
            )

        except Exception as error:
            failed += 1
            print(f"  [ERROR] {error}\n")

        time.sleep(0.5)

    # Step 7: Final report
    print("\n========== PIPELINE SUMMARY ==========")
    print(f"Domain: {domain}")
    print(f"Processed: {len(candidates)}")
    print(f"Saved: {saved}")
    print(f"Unsuitable: {rejected}")
    print(f"Failed: {failed}")
    print("Approval status: Pending")
    print("======================================")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate internal link opportunities."
    )

    parser.add_argument(
        "domain",
        nargs="?",
        default="saleshandy.com",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Maximum new pairs to process. Use 0 for all.",
    )

    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="Optional semantic similarity threshold.",
    )

    args = parser.parse_args()

    generate_opportunities(
        domain=args.domain,
        limit=args.limit,
        threshold=args.threshold,
    )
