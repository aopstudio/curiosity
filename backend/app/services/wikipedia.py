"""Optional live Wikipedia lookup. The app never depends on it being reachable."""

from __future__ import annotations

from urllib.parse import quote

import httpx

from ..config import settings


class WikipediaUnavailable(RuntimeError):
    pass


class WikipediaService:
    def __init__(self, *, enabled: bool | None = None, timeout: float | None = None):
        self.enabled = settings.wikipedia_enabled if enabled is None else enabled
        self.timeout = settings.wikipedia_timeout if timeout is None else timeout

    def _client(self) -> httpx.Client:
        return httpx.Client(
            timeout=self.timeout,
            headers={
                "User-Agent": settings.wikipedia_user_agent,
                "Accept": "application/json",
            },
            follow_redirects=True,
        )

    def search(self, query: str, limit: int = 5, lang: str | None = None) -> list[dict]:
        if not self.enabled:
            raise WikipediaUnavailable("维基百科检索已在服务端关闭")
        query = query.strip()
        if not query:
            return []
        language = (lang or settings.wikipedia_lang or "zh").replace("_", "-")
        if language not in {"zh", "en"}:
            language = "zh"
        url = f"https://{language}.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": max(1, min(10, limit)),
            "format": "json",
            "utf8": 1,
        }
        try:
            with self._client() as client:
                response = client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WikipediaUnavailable("暂时无法连接维基百科，请稍后再试") from exc
        if not isinstance(data, dict) or "query" not in data:
            raise WikipediaUnavailable("检索请求未成功，请稍后再试")
        results = []
        for item in data.get("query", {}).get("search", []):
            title = item.get("title", "")
            page_url = f"https://{language}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
            results.append(
                {
                    "title": title,
                    "snippet": _strip_tags(item.get("snippet", "")),
                    "pageid": item.get("pageid"),
                    "url": page_url,
                    "language": language,
                }
            )
        return results

    def summary(self, title: str, lang: str | None = None) -> dict:
        if not self.enabled:
            raise WikipediaUnavailable("维基百科内容已在服务端关闭")
        language = (lang or settings.wikipedia_lang or "zh").replace("_", "-")
        url = f"https://{language}.wikipedia.org/api/rest_v1/page/summary/{quote(title, safe='')}"
        try:
            with self._client() as client:
                response = client.get(url)
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WikipediaUnavailable("暂时无法连接维基百科，请稍后再试") from exc
        return {
            "title": data.get("title"),
            "description": data.get("description"),
            "summary": data.get("extract"),
            "image_url": (data.get("thumbnail") or {}).get("source"),
            "source_url": (data.get("content_urls") or {}).get("desktop", {}).get("page"),
        }


def _strip_tags(html: str) -> str:
    import re

    return re.sub(r"<[^>]+>", "", html or "").replace("&quot;", '"').strip()
