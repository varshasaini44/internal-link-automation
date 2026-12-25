from urllib.parse import urlparse


def _estimate_page_importance(destination_page: dict) -> float:
    """Simple heuristic (0-100): shorter URL paths score higher."""
    path = urlparse(destination_page.get("url") or "").path.strip("/")
    depth = len(path.split("/")) if path else 0

    if depth <= 1:
        return 90.0
    if depth == 2:
        return 75.0
    return 60.0


def calculate_opportunity_score(
    similarity: float,
    recommendation: dict,
    destination_page: dict,
) -> tuple[float, str]:
    """Weighted score: Semantic 40%, Contextual fit 30%, Destination usefulness 20%, Page importance 10%."""
    semantic_100 = max(0.0, min(100.0, similarity * 100.0))
    contextual_fit = max(0.0, min(100.0, recommendation.get("contextual_fit", 70.0)))
    dest_usefulness = max(0.0, min(100.0, recommendation.get("destination_usefulness", 70.0)))
    page_importance = _estimate_page_importance(destination_page)

    score = round(
        (semantic_100 * 0.40)
        + (contextual_fit * 0.30)
        + (dest_usefulness * 0.20)
        + (page_importance * 0.10),
        2,
    )

    if score >= 80:
        priority = "High"
    elif score >= 65:
        priority = "Medium"
    else:
        priority = "Low"

    return score, priority