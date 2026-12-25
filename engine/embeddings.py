import sys
import time
import requests
from config import EMBEDDING_DIM, LLM_API_KEY
from database.operations import get_pages_by_domain, update_page_embedding

EMBED_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:embedContent"


def build_page_text(page: dict) -> str:
    """Combine title, H1, H2s, and opening body text for semantic embedding."""
    h2s = " | ".join(page.get("h2s") or [])
    content = (page.get("content") or "")[:2000]
    parts = [
        f"Title: {page.get('title') or ''}",
        f"H1: {page.get('h1') or ''}",
        f"Headings: {h2s}" if h2s else "",
        content,
    ]
    return "\n".join(p for p in parts if p.strip())


def get_embedding(text: str) -> list[float]:
    if not LLM_API_KEY:
        raise ValueError("Missing LLM_API_KEY in .env")

    resp = requests.post(
        f"{EMBED_URL}?key={LLM_API_KEY}",
        json={
            "model": "models/gemini-embedding-001",
            "content": {"parts": [{"text": text}]},
            "outputDimensionality": EMBEDDING_DIM,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["embedding"]["values"]


def generate_embeddings_for_domain(domain: str, force: bool = False) -> int:
    pages = get_pages_by_domain(domain)
    to_embed = [p for p in pages if force or not p.get("embedding")]

    if not to_embed:
        print(f"All {len(pages)} pages for {domain} already have embeddings.")
        return 0

    print(f"Generating embeddings for {len(to_embed)} pages via Gemini API...")
    saved = 0
    for idx, page in enumerate(to_embed, start=1):
        text = build_page_text(page)
        vector = get_embedding(text)
        update_page_embedding(page["page_id"], vector)
        saved += 1
        print(f"  [{idx}/{len(to_embed)}] Embedded: {page['url']}")
        time.sleep(0.5)  # Gentle pacing for free tier

    print(f"\nDone! Saved embeddings for {saved} pages.")
    return saved


if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) >= 2 else "saleshandy.com"
    generate_embeddings_for_domain(domain)