import sys
import time
from urllib.parse import urlparse

from config import CRAWL_DELAY_SECONDS, MAX_CRAWL_PAGES
from crawler.extract import extract_page
from crawler.sitemap import discover_urls
from database.operations import upsert_page


def crawl_website(site_url: str, limit: int = MAX_CRAWL_PAGES) -> int:
    if not site_url.startswith(("http://", "https://")):
        site_url = f"https://{site_url}"

    target_domain = urlparse(site_url).netloc.lower().removeprefix("www.")
    print(f"Discovering URLs from sitemap for {target_domain} (limit={limit})...")

    urls, _ = discover_urls(site_url, limit=limit)
    print(f"Found {len(urls)} crawlable URLs.\n")

    if not urls:
        print("No URLs found in sitemap. Check that /sitemap.xml exists and is accessible.")
        return 0

    saved_count = 0
    for idx, url in enumerate(urls, start=1):
        print(f"[{idx}/{len(urls)}] Crawling: {url}")
        record = extract_page(url, target_domain)
        if record:
            upsert_page(record)
            saved_count += 1
            print(
                f"  [SAVED] {len(record['paragraphs'])} paragraphs | "
                f"{len(record['existing_links'])} body links"
            )
        time.sleep(CRAWL_DELAY_SECONDS)

    print(f"\nDone! Saved {saved_count} pages to Supabase for {target_domain}.")
    return saved_count


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m crawler.run https://example.com [limit]")
        sys.exit(1)

    target_site = sys.argv[1]
    page_limit = int(sys.argv[2]) if len(sys.argv) >= 3 else MAX_CRAWL_PAGES
    crawl_website(target_site, limit=page_limit)