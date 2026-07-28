import asyncio
import re
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from .models import SearchRequest, Source


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class PublicBookClient:
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self.client = client or httpx.AsyncClient(timeout=12, follow_redirects=True)
        self._owns_client = client is None

    async def close(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    async def search(self, request: SearchRequest) -> tuple[list[dict], list[Source], list[str]]:
        calls = [self._google(request), self._open_library(request), self._internet_archive(request)]
        results = await asyncio.gather(*calls, return_exceptions=True)
        records: list[dict] = []
        sources: list[Source] = []
        warnings: list[str] = []
        for provider, result in zip(("Google Books", "Open Library", "Internet Archive"), results):
            if isinstance(result, Exception):
                warnings.append(f"{provider} 暂时不可用：{type(result).__name__}")
            else:
                provider_records, source = result
                records.extend(provider_records)
                sources.append(source)
        return records, sources, warnings

    async def _google(self, req: SearchRequest):
        terms = [f'intitle:"{req.title}"']
        if req.author: terms.append(f'inauthor:"{req.author}"')
        if req.isbn: terms.append(f"isbn:{clean_isbn(req.isbn)}")
        url = "https://www.googleapis.com/books/v1/volumes?q=" + quote(" ".join(terms)) + "&maxResults=20"
        data = (await self.client.get(url)).raise_for_status().json()
        records = []
        for item in data.get("items", []):
            info = item.get("volumeInfo", {})
            identifiers = {x.get("type"): x.get("identifier") for x in info.get("industryIdentifiers", [])}
            records.append({"provider": "Google Books", "provider_id": item.get("id", ""), "url": info.get("infoLink", url),
                "title": info.get("title"), "subtitle": info.get("subtitle"), "authors": info.get("authors", []),
                "publisher": info.get("publisher"), "published": info.get("publishedDate"), "isbn": identifiers.get("ISBN_13") or identifiers.get("ISBN_10"),
                "language": info.get("language"), "pages": info.get("pageCount"), "description": info.get("description"),
                "subjects": info.get("categories", []), "edition": info.get("contentVersion")})
        return records, Source(provider="Google Books", url=url, retrieved_at=now_iso())

    async def _open_library(self, req: SearchRequest):
        params = [f"title={quote(req.title)}", "limit=20"]
        if req.author: params.append(f"author={quote(req.author)}")
        if req.isbn: params.append(f"isbn={quote(clean_isbn(req.isbn))}")
        url = "https://openlibrary.org/search.json?" + "&".join(params)
        data = (await self.client.get(url)).raise_for_status().json()
        records = [{"provider": "Open Library", "provider_id": d.get("key", "").split("/")[-1], "url": "https://openlibrary.org" + d.get("key", ""),
            "title": d.get("title"), "authors": d.get("author_name", []), "publisher": (d.get("publisher") or [None])[0],
            "published": str(d.get("first_publish_year") or ""), "isbn": (d.get("isbn") or [None])[0], "language": (d.get("language") or [None])[0],
            "pages": d.get("number_of_pages_median"), "description": None, "subjects": (d.get("subject") or [])[:8], "edition": None}
            for d in data.get("docs", [])]
        return records, Source(provider="Open Library", url=url, retrieved_at=now_iso())

    async def _internet_archive(self, req: SearchRequest):
        query = f'title:"{req.title}"' + (f' AND creator:"{req.author}"' if req.author else "")
        fields = "identifier,title,creator,publisher,date,language,description,subject,isbn"
        url = f"https://archive.org/advancedsearch.php?q={quote(query)}&fl[]={quote(fields)}&rows=20&page=1&output=json"
        data = (await self.client.get(url)).raise_for_status().json()
        records = []
        for d in data.get("response", {}).get("docs", []):
            records.append({"provider": "Internet Archive", "provider_id": d.get("identifier", ""), "url": f'https://archive.org/details/{d.get("identifier", "")}',
                "title": d.get("title"), "authors": as_list(d.get("creator")), "publisher": d.get("publisher"), "published": str(d.get("date") or ""),
                "isbn": first(d.get("isbn")), "language": first(d.get("language")), "pages": None, "description": first(d.get("description")),
                "subjects": as_list(d.get("subject"))[:8], "edition": None})
        return records, Source(provider="Internet Archive", url=url, retrieved_at=now_iso())


def first(value):
    return value[0] if isinstance(value, list) and value else value


def as_list(value):
    return value if isinstance(value, list) else ([value] if value else [])


def clean_isbn(value: str) -> str:
    return re.sub(r"[^0-9Xx]", "", value)
