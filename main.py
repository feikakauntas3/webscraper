import asyncio
import sys
from json_report import write_json_report
from asynccrawler import AsyncCrawler


def main() -> None:
    if len(sys.argv) < 2:
        print("no website provided")
        sys.exit(1)
    if len(sys.argv) > 4:
        print("too many arguments provided")
        sys.exit(1)

    max_concurrency = 5
    max_pages = 10

    if len(sys.argv) >= 3:
        max_concurrency = int(sys.argv[2])
    if len(sys.argv) >= 4:
        max_pages = int(sys.argv[3])

    base_url = sys.argv[1]
    print(f"starting crawl of: {base_url}")
    page_data = asyncio.run(_crawl(base_url, max_concurrency, max_pages))

    write_json_report(page_data)


async def _crawl(base_url: str, max_concurrency: int, max_pages: int | None) -> dict[str, dict]:
    async with AsyncCrawler(base_url, max_concurrency, max_pages) as crawler:
        await crawler.crawl_page(base_url)
    return crawler.page_data


if __name__ == "__main__":
    main()