"""Auxiliary DuckDuckGo search client with randomized jitter exponential backoff."""

import asyncio
import random
import re
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import unquote
import httpx
from loguru import logger

from core.schemas import ScrapedDocumentSchema
from ingestion.sources.base import BaseIngestionSource, canonicalize_url

DDG_HTML_URL = "https://html.duckduckgo.com/html/"
USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:123.0) Gecko/20100101 Firefox/123.0",
]


class DuckDuckGoSource(BaseIngestionSource):
    """Auxiliary long-tail search engine with exponential backoff and jitter."""

    def __init__(self, timeout: float = 8.0, max_retries: int = 2):
        super().__init__(name="duckduckgo")
        self.timeout = timeout
        self.max_retries = max_retries

    async def fetch(self, query: str, max_results: int = 5) -> list[ScrapedDocumentSchema]:
        """Execute DuckDuckGo HTML search and extract ranked candidate links and snippets."""
        results: list[ScrapedDocumentSchema] = []

        for attempt in range(self.max_retries + 1):
            headers = {
                "User-Agent": random.choice(USER_AGENTS),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
            try:
                async with httpx.AsyncClient(timeout=self.timeout, headers=headers, follow_redirects=True) as client:
                    data = {"q": query, "b": ""}
                    resp = await client.post(DDG_HTML_URL, data=data)

                    if resp.status_code == 200:
                        parsed_items = self._parse_results(resp.text)
                        for item in parsed_items[:max_results]:
                            doc = ScrapedDocumentSchema(
                                url=item["url"],
                                raw_html=item["snippet"],
                                clean_markdown=f"# {item['title']}\n\n{item['snippet']}",
                            )
                            doc.compute_hash()
                            results.append(doc)
                        return results
                    elif resp.status_code in (429, 202):
                        # Exponential backoff with jitter: 1.5 * 2^k + Uniform(0, 1)
                        wait_sec = min(10.0, 1.5 * (2**attempt) + random.uniform(0.1, 1.0))
                        logger.debug(f"DuckDuckGo rate-limited (HTTP {resp.status_code}). Backing off {wait_sec:.2f}s...")
                        await asyncio.sleep(wait_sec)
                    else:
                        logger.debug(f"DuckDuckGo returned HTTP {resp.status_code}")
                        break
            except Exception as e:
                logger.debug(f"DuckDuckGo attempt {attempt} failed: {e}")
                await asyncio.sleep(1.0)

        return results

    def parse_html(self, html: str, max_results: int = 5) -> list[ScrapedDocumentSchema]:
        """Parse raw HTML and return list of ScrapedDocumentSchema documents."""
        parsed_items = self._parse_results(html)
        results = []
        for item in parsed_items[:max_results]:
            doc = ScrapedDocumentSchema(
                url=item["url"],
                raw_html=item["snippet"],
                clean_markdown=f"# {item['title']}\n\n{item['snippet']}",
            )
            doc.compute_hash()
            results.append(doc)
        return results

    def _parse_results(self, html: str) -> list[dict[str, str]]:
        """Extract links, titles, and snippets from DuckDuckGo HTML response."""
        class ResultParser(HTMLParser):
            """Collect title, URL and snippet anchors in document order."""

            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.items = []
                self.title = ""
                self.current = None
                self.current_has_title = False
                self.title_for_current = False
                self.div_depth = 0
                self.result_depth = None
                self.in_heading = False
                self.anchor = None
                self.anchor_text = []

            def flush(self):
                if self.current is not None:
                    self.items.append(self.current)
                    self.current = None
                self.current_has_title = False

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                classes = set((attrs.get("class") or "").split())
                if tag == "div":
                    self.div_depth += 1
                    if "result" in classes:
                        self.flush()
                        self.title = ""
                        self.result_depth = self.div_depth
                if tag == "h2":
                    self.in_heading = True
                if tag != "a":
                    return
                self.anchor = None
                self.anchor_text = []
                if "result__a" in classes or self.in_heading:
                    # Support URL-first legacy markup and title-first modern markup.
                    # A title may complete an untitled result unless its own URL
                    # explicitly identifies a different result.
                    title_href = attrs.get("href") or ""
                    title_url = source._extract_real_url(title_href)
                    title_url = canonicalize_url(title_url) if title_url else None
                    self.title_for_current = (
                        self.current is not None and not self.current_has_title
                        and (title_url is None or title_url == self.current["url"])
                    )
                    if not self.title_for_current:
                        self.flush()
                        self.title = ""
                    self.anchor = "title"
                elif "result__url" in classes:
                    self.flush()
                    raw_url = attrs.get("href") or ""
                    real_url = source._extract_real_url(raw_url)
                    canon = canonicalize_url(real_url) if real_url else None
                    if canon:
                        self.current = {
                            "url": canon,
                            "title": self.title or "Web Search Result",
                            "snippet": canon,
                        }
                        self.current_has_title = bool(self.title)
                    self.title = ""
                elif "result__snippet" in classes:
                    self.anchor = "snippet"

            def handle_data(self, data):
                if self.anchor is not None:
                    self.anchor_text.append(data)

            def handle_endtag(self, tag):
                if tag == "h2":
                    self.in_heading = False
                if tag == "div":
                    if self.result_depth == self.div_depth:
                        self.flush()
                        self.title = ""
                        self.result_depth = None
                    self.div_depth = max(0, self.div_depth - 1)
                if tag != "a" or self.anchor is None:
                    return
                body = "".join(self.anchor_text).strip()
                if self.anchor == "title":
                    if self.title_for_current and self.current is not None:
                        self.current["title"] = body or "Web Search Result"
                        self.current_has_title = True
                    else:
                        self.title = body
                elif self.anchor == "snippet" and self.current is not None:
                    self.current["snippet"] = body
                    self.flush()
                self.anchor = None
                self.anchor_text = []

        source = self
        parser = ResultParser()
        parser.feed(html)
        parser.close()
        parser.flush()
        return parser.items

    def _extract_real_url(self, ddg_link: str) -> Optional[str]:
        """Decode DuckDuckGo redirection link (/l/?uddg=...)."""
        if "uddg=" in ddg_link:
            match = re.search(r"uddg=([^&]+)", ddg_link)
            if match:
                return unquote(match.group(1))
        if ddg_link.startswith("http"):
            return ddg_link
        return None
