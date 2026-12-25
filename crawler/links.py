from urllib.parse import urljoin, urlparse, urlunparse
from bs4 import BeautifulSoup

EXCLUDED_EXTENSIONS = (
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg",
    ".pdf", ".zip", ".mp4", ".mp3", ".css", ".js", ".xml",
)

EXCLUDED_PATTERNS = (
    "/login", "/signin", "/signup", "/register", "/cart",
    "/checkout", "/account", "/search", "/wp-admin", "/wp-login",
    "/wp-json", "/feed", "/tag/", "/author/",
)


def normalize_url(url: str, base_url: str | None = None) -> str | None:
    """Resolve relative links and strip query strings, fragments, and trailing slashes."""
    if not url:
        return None
    url = url.strip()
    if url.startswith(("mailto:", "tel:", "javascript:", "#")):
        return None

    full_url = urljoin(base_url, url) if base_url else url
    parsed = urlparse(full_url)

    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None

    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"

    return urlunparse((scheme, netloc, path, "", "", ""))


def is_same_domain(url: str, target_domain: str) -> bool:
    """Check if URL belongs to the target domain (handles www. vs non-www)."""
    netloc = urlparse(url).netloc.lower().removeprefix("www.")
    target = target_domain.lower().removeprefix("www.")
    return netloc == target


def is_crawlable_url(url: str) -> bool:
    """Filter out assets and non-content utility pages."""
    path = urlparse(url).path.lower()
    if any(path.endswith(ext) for ext in EXCLUDED_EXTENSIONS):
        return False
    if any(pattern in path for pattern in EXCLUDED_PATTERNS):
        return False
    return True


def extract_body_internal_links(
    html: str, page_url: str, target_domain: str
) -> list[dict]:
    """Extract internal links from main content only (excludes nav, header, footer, sidebar)."""
    soup = BeautifulSoup(html, "lxml")

    # Prefer <main> or <article> if present; otherwise strip page chrome
    container = soup.find("main") or soup.find("article") or soup.body
    if not container:
        return []

    for tag in container.find_all(["nav", "header", "footer", "aside", "script", "style"]):
        tag.decompose()

    links = []
    seen = set()
    normalized_page = normalize_url(page_url)

    for a in container.find_all("a", href=True):
        target_url = normalize_url(a["href"], base_url=page_url)
        if not target_url or target_url == normalized_page:
            continue
        if not is_same_domain(target_url, target_domain):
            continue
        if not is_crawlable_url(target_url):
            continue

        anchor = " ".join(a.get_text(" ", strip=True).split())
        key = (target_url, anchor.lower())
        if key not in seen:
            seen.add(key)
            links.append({"url": target_url, "anchor": anchor})

    return links