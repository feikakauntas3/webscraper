"""The asynchronous crawler's state container.

Only the crawl configuration is passed in. Everything else is either derived
from that configuration or created per instance, so callers don't have to
assemble and thread through a pile of related objects themselves.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from types import TracebackType
from urllib.parse import urlsplit

import aiohttp

from crawl import PageData, extract_page_data, normalize_url


@dataclass
class AsyncCrawler:
    """Holds the configuration and mutable state for one asynchronous crawl.

    Args:
        base_url: URL to start crawling from.
        max_concurrency: Maximum number of in-flight requests.
        max_pages: Maximum number of pages to crawl. When None, crawls indefinitely.
        session: Optional injected HTTP session. When omitted, entering the
            crawler as an async context manager creates and closes one.

    The remaining fields are instance state: ``base_domain`` is derived from
    ``base_url``, while ``page_data``, ``visited``, ``lock`` and ``semaphore``
    are created here instead of being passed in by the caller.
    """

    base_url: str
    max_concurrency: int = 5
    max_pages: int | None = None
    session: aiohttp.ClientSession | None = None

    base_domain: str = field(init=False)
    page_data: dict[str, PageData] = field(init=False, default_factory=dict)
    visited: set[str] = field(init=False, default_factory=set)
    lock: asyncio.Lock = field(init=False)
    semaphore: asyncio.Semaphore = field(init=False)
    _owns_session: bool = field(init=False, default=False)
    all_tasks: set = field(init=False, default_factory=set)
    should_stop: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        if self.max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1")
        self.base_domain = urlsplit(self.base_url).hostname or ""
        self.lock = asyncio.Lock()
        self.semaphore = asyncio.Semaphore(self.max_concurrency)
        self.all_tasks = set()
        self.should_stop = False

    async def __aenter__(self) -> AsyncCrawler:
        if self.session is None:
            self.session = aiohttp.ClientSession()
            self._owns_session = True
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._owns_session and self.session is not None:
            await self.session.close()
            self.session = None
            self._owns_session = False

    async def add_page_visit(self, normalized_url: str) -> bool:
        """Record a visit, returning True only if this is the first time.

        The check and the update share one critical section, so concurrent
        tasks can't both decide the same URL is unvisited and fetch it twice.
        """
        async with self.lock:
            if normalized_url in self.visited:
                return False  # already seen, caller should skip
            if self.max_pages is not None and len(self.visited) >= self.max_pages:
                self.should_stop = True
                print("Reached maximum number of pages to crawl.")
                return False
            self.visited.add(normalized_url)
            return True  # newly added, caller should crawl it

    async def get_html(self, url: str) -> str:
        """Fetch a URL with the shared session and return its HTML body.

        Raises on HTTP errors (4xx/5xx), non-HTML content, or network failures.
        """
        if self.session is None:
            raise RuntimeError(
                "session is not set; use the crawler as an async context manager"
            )
        try:
            async with self.session.get(
                url,
                headers={"User-Agent": "BootCrawler/1.0"},
                timeout=aiohttp.ClientTimeout(total=10),
            ) as response:
                # aiohttp.ClientResponseError is a ClientError, so it is
                # wrapped by the handler below just like the old requests version.
                response.raise_for_status()

                # Content-Type often looks like "text/html; charset=utf-8", so
                # drop the parameters and compare case-insensitively.
                content_type = (
                    response.headers.get("Content-Type", "")
                    .split(";", 1)[0]
                    .strip()
                    .lower()
                )
                if content_type != "text/html":
                    raise RuntimeError(
                        f"expected text/html from {url}, got {content_type!r}"
                    )

                return await response.text()
        except aiohttp.ClientError as exc:
            raise RuntimeError(f"failed to fetch {url}: {exc}") from exc

    async def crawl_page(self, current_url: str) -> None:
        """Crawl current_url and its same-host links into self.page_data.

        Keys are normalized URLs; the stored PageData keeps the original
        absolute URL.
        """

        if self.should_stop:
            return 

        if urlsplit(current_url).hostname != self.base_domain:
            print(
                f"{current_url} and base url {self.base_url} domain names differ, stopping"
            )
            return  # otherwise would crawl a different domain

        normalized = normalize_url(current_url)
        if not await self.add_page_visit(normalized):
            return  # already visited, skip it

        print(f"Getting html from {current_url}:")
        # Only the network call needs a permit, so skipped pages don't hold one.
        async with self.semaphore:
            html = await self.get_html(current_url)
        # page_data is shared state, so guard the write with the same lock.
        async with self.lock:
            self.page_data[normalized] = extract_page_data(html, current_url)

        tasks = [
            asyncio.create_task(self.crawl_page(link))
            for link in self.page_data[normalized]["outgoing_links"]
        ]
        self.all_tasks.update(tasks)
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                self.all_tasks.discard(task)

