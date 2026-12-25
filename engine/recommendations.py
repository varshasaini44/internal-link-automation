import json
import sys
import time
import requests
from config import LLM_API_KEY, LLM_MODEL

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _call_gemini_with_retry(prompt: str, max_retries: int = 4, base_delay: float = 3.0) -> dict:
    """Call Gemini API with exponential backoff on 429/5xx and timeout errors."""
    url = GEMINI_URL.format(model=LLM_MODEL)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }

    last_error = None
    for attempt in range(max_retries):
        try:
            resp = requests.post(
                f"{url}?key={LLM_API_KEY}",
                json=payload,
                timeout=30,
            )

            if resp.status_code in RETRYABLE_STATUS_CODES:
                wait_seconds = base_delay * (2 ** attempt)
                print(
                    f"  [RETRY {attempt + 1}/{max_retries}] "
                    f"API returned {resp.status_code}. Waiting {wait_seconds:.0f}s..."
                )
                time.sleep(wait_seconds)
                last_error = requests.HTTPError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                continue

            resp.raise_for_status()
            return resp.json()

        except (requests.Timeout, requests.ConnectionError) as exc:
            wait_seconds = base_delay * (2 ** attempt)
            print(
                f"  [RETRY {attempt + 1}/{max_retries}] "
                f"Network error ({exc}). Waiting {wait_seconds:.0f}s..."
            )
            time.sleep(wait_seconds)
            last_error = exc

    raise RuntimeError(f"Gemini API failed after {max_retries} retries: {last_error}")


def generate_contextual_suggestion(source_page: dict, destination_page: dict) -> dict:
    """Ask Gemini to pick an exact paragraph index and verbatim anchor text."""
    if not LLM_API_KEY:
        raise ValueError("Missing LLM_API_KEY in .env")

    paragraphs = (source_page.get("paragraphs") or [])[:25]
    if not paragraphs:
        return {"suitable": False}

    numbered_paragraphs = "\n".join(f"[{i}] {p}" for i, p in enumerate(paragraphs))
    dest_summary = (destination_page.get("content") or "")[:400]

    prompt = f"""You are an SEO internal linking editor.
Evaluate whether adding an internal link from the SOURCE page to the DESTINATION page is genuinely helpful to a reader.

SOURCE PAGE:
URL: {source_page.get('url')}
Title: {source_page.get('title')}
Numbered Paragraphs:
{numbered_paragraphs}

DESTINATION PAGE:
URL: {destination_page.get('url')}
Title: {destination_page.get('title')}
H1: {destination_page.get('h1')}
Summary: {dest_summary}

RULES:
1. Choose ONLY an existing paragraph index from the list above. Never invent text.
2. suggested_anchor MUST be an exact, natural phrase (2 to 6 words) that ALREADY appears verbatim inside that chosen paragraph.
3. Avoid generic anchors like "click here", "read more", or "learn more".
4. If no paragraph naturally fits the destination page, set "suitable": false.

Return ONLY valid JSON in this exact format:
{{
  "suitable": true,
  "paragraph_index": 0,
  "suggested_anchor": "exact phrase from paragraph",
  "reason": "1-2 sentence explanation of why this link helps the reader",
  "contextual_fit": 85,
  "destination_usefulness": 80
}}"""

    data = _call_gemini_with_retry(prompt)

    try:
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        result = json.loads(raw_text)
    except (KeyError, IndexError, json.JSONDecodeError, TypeError):
        return {"suitable": False}

    if not result.get("suitable"):
        return {"suitable": False}

    idx = result.get("paragraph_index")
    anchor = (result.get("suggested_anchor") or "").strip()

    # Anti-hallucination check: anchor must exist verbatim in the chosen paragraph
    if not isinstance(idx, int) or idx < 0 or idx >= len(paragraphs):
        return {"suitable": False}
    chosen_paragraph = paragraphs[idx]
    if not anchor or anchor.lower() not in chosen_paragraph.lower():
        return {"suitable": False}

    return {
        "suitable": True,
        "paragraph_index": idx,
        "suggested_anchor": anchor,
        "suggested_sentence": chosen_paragraph,
        "reason": (result.get("reason") or "").strip(),
        "contextual_fit": float(result.get("contextual_fit", 70)),
        "destination_usefulness": float(result.get("destination_usefulness", 70)),
    }


if __name__ == "__main__":
    from engine.matching import find_candidate_pairs

    domain = sys.argv[1] if len(sys.argv) >= 2 else "saleshandy.com"
    pairs = find_candidate_pairs(domain)
    if not pairs:
        print("No candidate pairs found.")
        sys.exit(0)

    pair = pairs[0]
    print(f"Testing top pair:\n  Source: {pair['source']['url']}\n  Dest:   {pair['destination']['url']}\n")
    suggestion = generate_contextual_suggestion(pair["source"], pair["destination"])
    print(json.dumps(suggestion, indent=2))