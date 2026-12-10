from typing import TypedDict
from urllib.parse import urljoin, urlparse, urlsplit
import requests
from bs4 import BeautifulSoup, Tag


class PageData(TypedDict):
    url: str
    heading: str
    first_paragraph: str
    outgoing_links: list[str]
    image_urls: list[str]


def normalize_url(url: str) -> str:
    """Strip the URL scheme and any trailing slashes."""
    if "://" in url:
        url = url.split("://", 1)[1]
    return url.rstrip("/")


def get_heading_from_html(html: str) -> str:
    """Takes in a string of html, returns the content of the <h1> tag if present, <h2> if <h1> is missing, empty string if both missing"""
    soup = BeautifulSoup(html, "html.parser")
    h_tag = soup.find("h1")
    if h_tag is None:
        h_tag = soup.find("h2")
    return h_tag.get_text(strip=True) if isinstance(h_tag, Tag) else ""


def get_first_paragraph_from_html(html: str) -> str:
    """search for <main> tag and return the contents of the first <p> tag inside it, if no such <p> exists, check the first overall <p> tag, if none return empty string lol"""
    soup = BeautifulSoup(html, "html.parser")
    main_tag = soup.find("main")
    p_tag = main_tag.find("p") if isinstance(main_tag, Tag) else None
    if p_tag is None:
        p_tag = soup.find("p")
    return p_tag.get_text(strip=True) if isinstance(p_tag, Tag) else "" 

def get_urls_from_html(html: str, base_url: str) -> list[str]:
    """Gets all the links (excluding img src) from html text. Uses base_url to turn relative urls into absolutes. Returns a list, doesn't normalize the URLs"""
    soup = BeautifulSoup(html, "html.parser")
    urls: list[str] = []
    for a_tag in soup.find_all("a"):
        href = a_tag.get("href")
        if isinstance(href, str):
            urls.append(urljoin(base_url, href))
    return urls

def get_images_from_html(html: str, base_url: str) -> list[str]:
    """Gets links to all images from an html document, returns them as absolute links in a list"""
    soup = BeautifulSoup(html, "html.parser")
    images: list[str] = []
    for img_tag in soup.find_all("img"):
        src = img_tag.get("src")
        if isinstance(src, str):
            images.append(urljoin(base_url, src))
    return images

def extract_page_data(html: str, page_url: str) -> PageData:
    """Returns a dict with page data. page_url must be absolute"""
    parsed = urlparse(page_url)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(
            f"page_url must be an absolute URL with a scheme and host, got {page_url!r}"
        )
    return {
        "url": page_url,
        "heading": get_heading_from_html(html),
        "first_paragraph": get_first_paragraph_from_html(html),
        "outgoing_links": get_urls_from_html(html, page_url),
        "image_urls": get_images_from_html(html, page_url),
    }


def get_html(url: str) -> str:
    """Fetch a URL and return its HTML body.

    Raises on HTTP errors (4xx/5xx), non-HTML content, or network failures.
    """
    try:
        # requests follows redirects automatically; timeout avoids hanging forever.
        r = requests.get(
            url,
            headers={"User-Agent": "BootCrawler/1.0"},
            timeout=10,
        )
        # Raises requests.HTTPError for any 4xx or 5xx status code.
        r.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"failed to fetch {url}: {exc}") from exc

    # Content-Type often looks like "text/html; charset=utf-8", so drop the
    # parameters and compare case-insensitively.
    content_type = r.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if content_type != "text/html":
        raise RuntimeError(f"expected text/html from {url}, got {content_type!r}")

    return r.text


def crawl_page(base_url: str, current_url: str, page_data: dict[str, PageData]) -> None:
    """Crawl current_url and its same-host links, recording pages in page_data.

    page_data is mutated in place and the same dict is passed to every recursive
    call, so all calls share one record of which pages have been visited.
    Keys are normalized URLs; the stored PageData keeps the original absolute URL.
    """
    if urlsplit(current_url).hostname != urlsplit(base_url).hostname:
        print(f"{current_url} and base url {base_url} domain names differ, stopping")
        return  # otherwise would crawl a different domain
    normalized = normalize_url(current_url)
    if normalized in page_data:
        print(f"{normalized} already visited, skipping")
        return  # means it was visited

    print(f"Getting html from {current_url}:")
    html = get_html(current_url)
    page_data[normalized] = extract_page_data(html, current_url)
    for r in page_data[normalized]["outgoing_links"]:
        crawl_page(base_url, r, page_data)
