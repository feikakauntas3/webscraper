import unittest
from unittest.mock import patch

from asynccrawler import AsyncCrawler
from main import main

from crawl import (
    PageData,
    extract_page_data,
    get_first_paragraph_from_html,
    get_heading_from_html,
    get_images_from_html,
    get_urls_from_html,
    normalize_url,
)


class TestNormalizeUrl(unittest.TestCase):
    """normalize_url returns a URL without its scheme and without trailing slashes."""

    def test_removes_https_scheme(self):
        self.assertEqual(
            normalize_url("https://www.boot.dev/blog/path"),
            "www.boot.dev/blog/path",
        )

    def test_removes_http_scheme(self):
        self.assertEqual(
            normalize_url("http://www.boot.dev/blog/path"),
            "www.boot.dev/blog/path",
        )

    def test_already_normalized_url_is_unchanged(self):
        self.assertEqual(
            normalize_url("www.boot.dev/blog/path"),
            "www.boot.dev/blog/path",
        )

    def test_domain_only_url(self):
        self.assertEqual(normalize_url("https://www.boot.dev"), "www.boot.dev")

    def test_domain_only_url_with_trailing_slash(self):
        self.assertEqual(normalize_url("https://www.boot.dev/"), "www.boot.dev")

    def test_removes_trailing_slash_from_path(self):
        self.assertEqual(
            normalize_url("https://www.boot.dev/blog/"),
            "www.boot.dev/blog",
        )

    def test_removes_multiple_trailing_slashes(self):
        self.assertEqual(
            normalize_url("https://www.boot.dev/blog///"),
            "www.boot.dev/blog",
        )

    def test_scheme_is_case_insensitive(self):
        self.assertEqual(
            normalize_url("HTTP://www.boot.dev/blog"),
            "www.boot.dev/blog",
        )

    def test_preserves_deep_paths_and_subdomains(self):
        self.assertEqual(
            normalize_url("https://docs.boot.dev/courses/python/intro/"),
            "docs.boot.dev/courses/python/intro",
        )

    def test_domain_without_www_is_kept(self):
        self.assertEqual(
            normalize_url("https://boot.dev/blog/"),
            "boot.dev/blog",
        )

    def test_preserves_port(self):
        self.assertEqual(
            normalize_url("http://localhost:8000/blog/"),
            "localhost:8000/blog",
        )

    def test_preserves_query_string(self):
        self.assertEqual(
            normalize_url("https://www.boot.dev/search?q=crawling"),
            "www.boot.dev/search?q=crawling",
        )

    def test_preserves_fragment(self):
        self.assertEqual(
            normalize_url("https://www.boot.dev/blog#comments"),
            "www.boot.dev/blog#comments",
        )

    def test_scheme_like_text_in_path_is_untouched(self):
        self.assertEqual(
            normalize_url("https://www.boot.dev/http://example.com/"),
            "www.boot.dev/http://example.com",
        )

    def test_empty_string(self):
        self.assertEqual(normalize_url(""), "")


class TestHeadingExtractor(unittest.TestCase):
    """get_heading_from_html prefers <h1>, falls back to <h2>, else returns ''."""

    def test_extracts_h1(self):
        self.assertEqual(
            get_heading_from_html("<h1>Hello world</h1>"),
            "Hello world",
        )

    def test_extracts_h2_when_no_h1(self):
        self.assertEqual(
            get_heading_from_html("<h2>Subtitle</h2>"),
            "Subtitle",
        )

    def test_h1_takes_priority_over_h2(self):
        self.assertEqual(
            get_heading_from_html("<h1>Main</h1><h2>Subtitle</h2>"),
            "Main",
        )

    def test_h1_takes_priority_even_when_it_comes_later(self):
        self.assertEqual(
            get_heading_from_html("<h2>Subtitle</h2><h1>Main</h1>"),
            "Main",
        )

    def test_first_h1_when_several_are_present(self):
        self.assertEqual(
            get_heading_from_html("<h1>First</h1><h1>Second</h1>"),
            "First",
        )

    def test_first_h2_when_no_h1_and_several_h2s(self):
        self.assertEqual(
            get_heading_from_html("<h2>First</h2><h2>Second</h2>"),
            "First",
        )

    def test_heading_nested_in_other_markup(self):
        self.assertEqual(
            get_heading_from_html("<div class='post'><h1>Nested title</h1></div>"),
            "Nested title",
        )

    def test_decodes_html_entities(self):
        self.assertEqual(
            get_heading_from_html("<h1>Tom &amp; Jerry</h1>"),
            "Tom & Jerry",
        )

    def test_strips_surrounding_whitespace(self):
        self.assertEqual(
            get_heading_from_html("<h1>\n  Spaced title \n</h1>"),
            "Spaced title",
        )

    def test_strips_whitespace_inside_nested_tags(self):
        # strip=True strips each text node separately, so the space is lost.
        self.assertEqual(
            get_heading_from_html("<h1>Hello <em>world</em>!</h1>"),
            "Helloworld!",
        )

    def test_tag_names_are_case_insensitive(self):
        self.assertEqual(
            get_heading_from_html("<H1>Uppercase tag</H1>"),
            "Uppercase tag",
        )

    def test_unclosed_heading_tag(self):
        self.assertEqual(
            get_heading_from_html("<h1>Unclosed title"),
            "Unclosed title",
        )

    def test_empty_h1_does_not_fall_back_to_h2(self):
        self.assertEqual(
            get_heading_from_html("<h1></h1><h2>Subtitle</h2>"),
            "",
        )

    def test_no_headings_returns_empty_string(self):
        self.assertEqual(
            get_heading_from_html("<p>Some paragraph</p>"),
            "",
        )

    def test_only_h3_returns_empty_string(self):
        self.assertEqual(
            get_heading_from_html("<h3>Minor heading</h3>"),
            "",
        )

    def test_empty_html_returns_empty_string(self):
        self.assertEqual(get_heading_from_html(""), "")


class TestFirstParagraphExtractor(unittest.TestCase):
    """get_first_paragraph_from_html prefers the first <p> inside <main>, then any <p>."""

    def test_extracts_first_paragraph_inside_main(self):
        self.assertEqual(
            get_first_paragraph_from_html("<main><p>Inside main</p></main>"),
            "Inside main",
        )

    def test_prefers_paragraph_inside_main_over_one_before_it(self):
        self.assertEqual(
            get_first_paragraph_from_html(
                "<p>Outside first</p><main><p>Inside main</p></main>"
            ),
            "Inside main",
        )

    def test_paragraph_inside_main_is_found_when_nested_deeper(self):
        self.assertEqual(
            get_first_paragraph_from_html(
                "<main><div><p>Nested paragraph</p></div></main>"
            ),
            "Nested paragraph",
        )

    def test_first_of_several_paragraphs_inside_main(self):
        self.assertEqual(
            get_first_paragraph_from_html(
                "<main><p>First</p><p>Second</p></main>"
            ),
            "First",
        )

    def test_falls_back_to_first_overall_paragraph_when_no_main(self):
        self.assertEqual(
            get_first_paragraph_from_html("<p>First</p><p>Second</p>"),
            "First",
        )

    def test_falls_back_when_main_has_no_paragraph(self):
        self.assertEqual(
            get_first_paragraph_from_html(
                "<main><h1>Title</h1></main><p>Outside</p>"
            ),
            "Outside",
        )

    def test_empty_paragraph_inside_main_does_not_fall_back(self):
        self.assertEqual(
            get_first_paragraph_from_html(
                "<main><p></p><p>Second</p></main><p>Outside</p>"
            ),
            "",
        )

    def test_strips_surrounding_whitespace(self):
        self.assertEqual(
            get_first_paragraph_from_html("<main><p>\n  Spaced text \n</p></main>"),
            "Spaced text",
        )

    def test_strips_whitespace_inside_nested_tags(self):
        self.assertEqual(
            get_first_paragraph_from_html("<main><p>Hello <em>world</em>!</p></main>"),
            "Helloworld!",
        )

    def test_decodes_html_entities(self):
        self.assertEqual(
            get_first_paragraph_from_html("<p>Tom &amp; Jerry</p>"),
            "Tom & Jerry",
        )

    def test_tag_names_are_case_insensitive(self):
        self.assertEqual(
            get_first_paragraph_from_html("<MAIN><P>Uppercase tags</P></MAIN>"),
            "Uppercase tags",
        )

    def test_no_paragraphs_returns_empty_string(self):
        self.assertEqual(
            get_first_paragraph_from_html("<main><h1>Title</h1></main>"),
            "",
        )

    def test_empty_html_returns_empty_string(self):
        self.assertEqual(get_first_paragraph_from_html(""), "")


class TestUrlExtractor(unittest.TestCase):
    """get_urls_from_html collects only <a href> values as absolute URLs; <img> is ignored."""

    def test_finds_single_absolute_anchor(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="https://www.boot.dev/blog">Blog</a>',
                "https://www.boot.dev",
            ),
            ["https://www.boot.dev/blog"],
        )

    def test_finds_relative_anchor_with_leading_slash(self):
        self.assertEqual(
            get_urls_from_html('<a href="/blog">Blog</a>', "https://www.boot.dev"),
            ["https://www.boot.dev/blog"],
        )

    def test_finds_relative_anchor_without_leading_slash(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="blog/post">Post</a>', "https://www.boot.dev"
            ),
            ["https://www.boot.dev/blog/post"],
        )

    def test_relative_url_replaces_last_segment_of_base(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="post">Post</a>', "https://www.boot.dev/blog"
            ),
            ["https://www.boot.dev/post"],
        )

    def test_does_not_find_image_src(self):
        self.assertEqual(
            get_urls_from_html(
                '<img src="/images/logo.png" alt="Logo">'
                '<img src="https://cdn.boot.dev/pic.png">',
                "https://www.boot.dev",
            ),
            [],
        )

    def test_finds_anchors_only_ignoring_images(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="/one">One</a>'
                '<img src="/logo.png">'
                '<a href="/two">Two</a>',
                "https://www.boot.dev",
            ),
            [
                "https://www.boot.dev/one",
                "https://www.boot.dev/two",
            ],
        )

    def test_finds_anchors_nested_in_other_markup_and_ignores_images(self):
        self.assertEqual(
            get_urls_from_html(
                "<div><main><a href='/deep'>Deep</a></main></div>"
                "<section><img src='/pic.png'></section>",
                "https://www.boot.dev",
            ),
            ["https://www.boot.dev/deep"],
        )

    def test_skips_anchor_without_href(self):
        self.assertEqual(
            get_urls_from_html("<a>No link</a>", "https://www.boot.dev"),
            [],
        )

    def test_ignores_image_without_src(self):
        self.assertEqual(
            get_urls_from_html("<img alt='Logo'>", "https://www.boot.dev"),
            [],
        )

    def test_empty_href_joins_to_base_url(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="">Home</a>', "https://www.boot.dev/blog"
            ),
            ["https://www.boot.dev/blog"],
        )

    def test_fragment_only_link(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="#comments">Comments</a>', "https://www.boot.dev/blog"
            ),
            ["https://www.boot.dev/blog#comments"],
        )

    def test_protocol_relative_url(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="//cdn.boot.dev/page">CDN</a>', "https://www.boot.dev"
            ),
            ["https://cdn.boot.dev/page"],
        )

    def test_does_not_normalize_urls(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="https://www.boot.dev/blog/">Blog</a>',
                "https://www.boot.dev",
            ),
            ["https://www.boot.dev/blog/"],
        )

    def test_duplicate_urls_are_kept(self):
        self.assertEqual(
            get_urls_from_html(
                '<a href="/blog">One</a><a href="/blog">Two</a>',
                "https://www.boot.dev",
            ),
            ["https://www.boot.dev/blog", "https://www.boot.dev/blog"],
        )

    def test_tag_names_are_case_insensitive(self):
        self.assertEqual(
            get_urls_from_html(
                '<A HREF="/upper">Upper</A><IMG SRC="/pic.png">',
                "https://www.boot.dev",
            ),
            ["https://www.boot.dev/upper"],
        )

    def test_no_tags_returns_empty_list(self):
        self.assertEqual(
            get_urls_from_html("<p>No links here</p>", "https://www.boot.dev"),
            [],
        )

    def test_empty_html_returns_empty_list(self):
        self.assertEqual(get_urls_from_html("", "https://www.boot.dev"), [])


class TestImageExtractor(unittest.TestCase):
    """get_images_from_html collects every <img src> as an absolute URL."""

    def test_finds_single_absolute_image(self):
        self.assertEqual(
            get_images_from_html(
                '<img src="https://cdn.boot.dev/logo.png">', "https://www.boot.dev"
            ),
            ["https://cdn.boot.dev/logo.png"],
        )

    def test_finds_relative_image_with_leading_slash(self):
        self.assertEqual(
            get_images_from_html('<img src="/images/logo.png">', "https://www.boot.dev"),
            ["https://www.boot.dev/images/logo.png"],
        )

    def test_finds_relative_image_without_leading_slash(self):
        self.assertEqual(
            get_images_from_html('<img src="images/logo.png">', "https://www.boot.dev"),
            ["https://www.boot.dev/images/logo.png"],
        )

    def test_protocol_relative_image(self):
        self.assertEqual(
            get_images_from_html('<img src="//cdn.boot.dev/logo.png">', "https://www.boot.dev"),
            ["https://cdn.boot.dev/logo.png"],
        )

    def test_finds_all_images_in_document_order(self):
        self.assertEqual(
            get_images_from_html(
                '<img src="/one.png"><img src="/two.png">', "https://www.boot.dev"
            ),
            ["https://www.boot.dev/one.png", "https://www.boot.dev/two.png"],
        )

    def test_finds_images_nested_in_other_markup(self):
        self.assertEqual(
            get_images_from_html(
                "<div><main><img src='/deep.png'></main></div>"
                "<section><img src='/other.png'></section>",
                "https://www.boot.dev",
            ),
            ["https://www.boot.dev/deep.png", "https://www.boot.dev/other.png"],
        )

    def test_does_not_find_anchor_hrefs(self):
        self.assertEqual(
            get_images_from_html('<a href="/blog">Blog</a>', "https://www.boot.dev"),
            [],
        )

    def test_skips_image_without_src(self):
        self.assertEqual(
            get_images_from_html("<img alt='Logo'>", "https://www.boot.dev"),
            [],
        )

    def test_empty_src_joins_to_base_url(self):
        self.assertEqual(
            get_images_from_html('<img src="">', "https://www.boot.dev/blog"),
            ["https://www.boot.dev/blog"],
        )

    def test_does_not_normalize_urls(self):
        self.assertEqual(
            get_images_from_html(
                '<img src="https://cdn.boot.dev/logo.png/">', "https://www.boot.dev"
            ),
            ["https://cdn.boot.dev/logo.png/"],
        )

    def test_decodes_html_entities_in_src(self):
        self.assertEqual(
            get_images_from_html('<img src="/pic?a=1&amp;b=2">', "https://www.boot.dev"),
            ["https://www.boot.dev/pic?a=1&b=2"],
        )

    def test_duplicate_urls_are_kept(self):
        self.assertEqual(
            get_images_from_html(
                '<img src="/logo.png"><img src="/logo.png">', "https://www.boot.dev"
            ),
            ["https://www.boot.dev/logo.png", "https://www.boot.dev/logo.png"],
        )

    def test_tag_names_are_case_insensitive(self):
        self.assertEqual(
            get_images_from_html('<IMG SRC="/PIC.PNG">', "https://www.boot.dev"),
            ["https://www.boot.dev/PIC.PNG"],
        )

    def test_no_images_returns_empty_list(self):
        self.assertEqual(
            get_images_from_html("<p>No images</p>", "https://www.boot.dev"),
            [],
        )

    def test_empty_html_returns_empty_list(self):
        self.assertEqual(get_images_from_html("", "https://www.boot.dev"), [])


class TestExtractPageData(unittest.TestCase):
    """extract_page_data returns a PageData dict and requires an absolute page_url."""

    def test_extract_page_data_basic(self):
        input_url = "https://crawler-test.com"
        input_body = """<html><body>
            <h1>Test Title</h1>
            <p>This is the first paragraph.</p>
            <a href="/link1">Link 1</a>
            <img src="/image1.jpg" alt="Image 1">
        </body></html>"""
        actual = extract_page_data(input_body, input_url)
        expected = {
            "url": "https://crawler-test.com",
            "heading": "Test Title",
            "first_paragraph": "This is the first paragraph.",
            "outgoing_links": ["https://crawler-test.com/link1"],
            "image_urls": ["https://crawler-test.com/image1.jpg"],
        }
        self.assertEqual(actual, expected)

    def test_returns_all_page_data_fields(self):
        html = (
            "<html><head><title>Ignored title</title></head><body>"
            "<h1>Main heading</h1>"
            "<main><p>First paragraph</p></main>"
            '<a href="/blog">Blog</a>'
            '<img src="/logo.png">'
            "</body></html>"
        )
        self.assertEqual(
            extract_page_data(html, "https://www.boot.dev/articles"),
            {
                "url": "https://www.boot.dev/articles",
                "heading": "Main heading",
                "first_paragraph": "First paragraph",
                "outgoing_links": ["https://www.boot.dev/blog"],
                "image_urls": ["https://www.boot.dev/logo.png"],
            },
        )

    def test_uses_page_url_as_provided_without_normalizing(self):
        result = extract_page_data("", "https://www.boot.dev/articles/")
        self.assertEqual(result["url"], "https://www.boot.dev/articles/")

    def test_empty_html_returns_empty_values(self):
        self.assertEqual(
            extract_page_data("", "https://www.boot.dev"),
            {
                "url": "https://www.boot.dev",
                "heading": "",
                "first_paragraph": "",
                "outgoing_links": [],
                "image_urls": [],
            },
        )

    def test_falls_back_to_h2_and_paragraph_outside_main(self):
        result = extract_page_data(
            "<h2>Subtitle</h2><p>Fallback paragraph</p>", "https://www.boot.dev"
        )
        self.assertEqual(result["heading"], "Subtitle")
        self.assertEqual(result["first_paragraph"], "Fallback paragraph")

    def test_result_keys_match_typed_dict(self):
        result = extract_page_data("", "https://www.boot.dev")
        self.assertEqual(set(result), set(PageData.__annotations__))

    def test_return_type_is_page_data_typed_dict(self):
        self.assertIs(extract_page_data.__annotations__["return"], PageData)

    def test_accepts_http_and_https_urls(self):
        for page_url in ("https://www.boot.dev", "http://www.boot.dev/blog"):
            with self.subTest(page_url=page_url):
                self.assertEqual(extract_page_data("", page_url)["url"], page_url)

    def test_raises_for_bare_domain(self):
        with self.assertRaisesRegex(ValueError, "absolute URL with a scheme and host"):
            extract_page_data("", "www.boot.dev/blog")

    def test_raises_for_path_only(self):
        with self.assertRaisesRegex(ValueError, "absolute"):
            extract_page_data("", "/blog/post")

    def test_raises_for_protocol_relative_url(self):
        with self.assertRaisesRegex(ValueError, "absolute"):
            extract_page_data("", "//www.boot.dev/blog")

    def test_raises_for_empty_url(self):
        with self.assertRaisesRegex(ValueError, "absolute"):
            extract_page_data("", "")

    def test_raises_for_scheme_without_host(self):
        with self.assertRaisesRegex(ValueError, "absolute"):
            extract_page_data("", "mailto:someone@example.com")


class TestCrawlPage(unittest.IsolatedAsyncioTestCase):
    """Crawler.crawl_page records same-host pages once, keyed by normalized URL."""

    async def test_crawls_same_host_pages_once_with_absolute_urls(self):
        pages = {
            "https://example.com/": (
                '<a href="/about">About</a>'
                '<a href="/contact">Contact</a>'
                '<a href="https://other.com/x">External</a>'
            ),
            "https://example.com/about": (
                '<a href="/">Home</a><a href="/about/">About with slash</a>'
            ),
            "https://example.com/contact": "<p>Contact us</p>",
        }
        fetched: list[str] = []

        async def fake_get_html(url):
            fetched.append(url)
            return pages[url]  # unexpected URL -> KeyError -> test fails

        crawler = AsyncCrawler("https://example.com/")
        with patch("asynccrawler.AsyncCrawler.get_html", side_effect=fake_get_html):
            await crawler.crawl_page("https://example.com/")

        result = crawler.page_data
        self.assertEqual(
            set(result), {"example.com", "example.com/about", "example.com/contact"}
        )
        self.assertEqual(result["example.com"]["url"], "https://example.com/")
        self.assertEqual(
            result["example.com/about"]["outgoing_links"],
            ["https://example.com/", "https://example.com/about/"],
        )
        self.assertEqual(
            fetched,
            [
                "https://example.com/",
                "https://example.com/about",
                "https://example.com/contact",
            ],
        )

    async def test_pre_visited_page_is_not_fetched_again(self):
        crawler = AsyncCrawler("https://example.com/")
        crawler.page_data["example.com"] = extract_page_data(
            "", "https://example.com/"
        )
        crawler.visited.add("example.com")
        with patch("asynccrawler.AsyncCrawler.get_html") as mock_get_html:
            await crawler.crawl_page("https://example.com/")
        mock_get_html.assert_not_called()
        self.assertEqual(list(crawler.page_data), ["example.com"])


class TestMain(unittest.TestCase):
    # Kept synchronous: main() calls asyncio.run(), which cannot be called from
    # inside an already-running event loop.
    def test_main_starts_from_the_argument_url(self):
        with (
            patch("sys.argv", ["main.py", "https://somewhere-else.dev/"]),
            patch(
                "asynccrawler.AsyncCrawler.get_html", return_value="<p>No links</p>"
            ) as mock_get_html,
        ):
            main()
        mock_get_html.assert_called_once_with("https://somewhere-else.dev/")


if __name__ == "__main__":
    unittest.main()
