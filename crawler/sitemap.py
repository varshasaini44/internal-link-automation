from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup

from config import MAX_CRAWL_PAGES, USER_AGENT
from crawler.links import is_crawlable_url, is_same_domain, normalize_url


def load_robots_parser(base_url: str) -> tuple[RobotFileParser, list[str]]:
    """Fetch robots.txt and return a parser plus any declared Sitemap URLs."""
    robots_url = f"{base_url.rstrip('/')}/robots.txt"
    rp = RobotFileParser()
    sitemaps = []

    try:
        resp = requests.get(robots_url, headers={"User-Agent": USER_AGENT}, timeout=10)
        if resp.status_code == 200:
            lines = resp.text.splitlines()
            rp.parse(lines)
            for line in lines:
                if line.lower().startswith("sitemap:"):
                    sm_url = line.split(":", 1)[1].strip()
                    if sm_url:
                        sitemaps.append(sm_url)
        else:
            rp.allow_all = True
    except requests.RequestException:
        rp.allow_all = True

    return rp, sitemaps


def _parse_sitemap_xml(sitemap_url: str, depth: int = 0) -> list[str]:
    """Recursively extract <loc> URLs from sitemap XML or sitemap index files."""
    if depth > 2:
        return []

    try:
        resp = requests.get(sitemap_url, headers={"User-Agent": USER_AGENT}, timeout=15)
        if resp.status_code != 200:
            return []
    except requests.RequestException:
        return []

    soup = BeautifulSoup(resp.text, "xml")
    urls = []

    # Handle sitemap index (sitemaps pointing to child sitemaps)
    child_sitemaps = soup.find_all("sitemap")
    if child_sitemaps:
        for sm in child_sitemaps:
            loc = sm.find("loc")
            if loc and loc.text:
                urls.extend(_parse_sitemap_xml(loc.text.strip(), depth=depth + 1))
                if len(urls) >= MAX_CRAWL_PAGES * 2:
                    break
        return urls

    # Standard urlset sitemap
    for url_tag in soup.find_all("url"):
        loc = url_tag.find("loc")
        if loc and loc.text:
            urls.append(loc.text.strip())

    return urls


def discover_urls(site_url: str, limit: int = MAX_CRAWL_PAGES) -> tuple[list[str], RobotFileParser]:
    """Discover clean, robots-allowed URLs from a website's sitemap."""
    if not site_url.startswith(("http://", "https://")):
        site_url = f"https://{site_url}"

    parsed = urlparse(site_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    target_domain = parsed.netloc.lower().removeprefix("www.")

    rp, robots_sitemaps = load_robots_parser(base_url)

    candidate_sitemaps = robots_sitemaps or [
        f"{base_url}/sitemap.xml",
        f"{base_url}/sitemap_index.xml",
    ]

    raw_urls = []
    for sm in candidate_sitemaps:
        raw_urls.extend(_parse_sitemap_xml(sm))
        if len(raw_urls) >= limit * 2:
            break

    clean_urls = []
    seen = set()
    for u in raw_urls:
        norm = normalize_url(u)
        if not norm or norm in seen:
            continue
        if not is_same_domain(norm, target_domain):
            continue
        if not is_crawlable_url(norm):
            continue
        if not rp.can_fetch(USER_AGENT, norm):
            continue

        seen.add(norm)
        clean_urls.append(norm)
        if len(clean_urls) >= limit:
            break

    return clean_urls, rp