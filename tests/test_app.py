from pathlib import Path

from fastapi.testclient import TestClient

from app.database import ReportStore
from app.main import app, get_service
from app.models import SearchRequest, Source
from app.service import BookIntelligenceService


class FakePublicClient:
    async def search(self, request: SearchRequest):
        records = [
            {"provider":"Google Books","provider_id":"g1","url":"https://books.google/g1","title":"The Hobbit","authors":["J. R. R. Tolkien"],"publisher":"Allen & Unwin","published":"1937","isbn":"9780007525492","language":"en","pages":310,"description":"A fantasy novel.","subjects":["Fantasy"],"edition":"1.0"},
            {"provider":"Open Library","provider_id":"OL1W","url":"https://openlibrary.org/OL1W","title":"The Hobbit","authors":["J. R. R. Tolkien"],"publisher":"Allen & Unwin","published":"1937","isbn":"9780007525492","language":"en","pages":310,"description":None,"subjects":["Fantasy"],"edition":None},
        ]
        sources = [Source(provider="Google Books", url="https://google.test/query", retrieved_at="2026-01-01T00:00:00+00:00"), Source(provider="Open Library", url="https://ol.test/query", retrieved_at="2026-01-01T00:00:00+00:00")]
        return records, sources, []


def test_service_verifies_cross_source_and_never_invents_toc():
    import asyncio
    report = asyncio.run(BookIntelligenceService(FakePublicClient()).build(SearchRequest(title="The Hobbit", author="Tolkien")))
    assert report.existence.status == "已验证"
    assert report.book["isbn"].status == "已验证"
    assert report.table_of_contents.value == "未找到"
    assert "不得虚构章节" in report.markdown
    assert len(report.editions) == 2


def test_http_create_and_exports(tmp_path: Path):
    app.dependency_overrides[get_service] = lambda: BookIntelligenceService(FakePublicClient())
    with TestClient(app) as client:
        app.state.store = ReportStore(str(tmp_path / "test.db"))
        response = client.post("/api/reports", json={"title":"The Hobbit","author":"Tolkien"})
        assert response.status_code == 200
        report_id = response.json()["id"]
        assert client.get(f"/api/reports/{report_id}/export.md").status_code == 200
        exported = client.get(f"/api/reports/{report_id}/export.json")
        assert exported.status_code == 200
        assert exported.json()["book"]["title"]["value"] == "The Hobbit"
    app.dependency_overrides.clear()


def test_missing_book_is_explicit():
    class Empty:
        async def search(self, request): return [], [], []
    import asyncio
    report = asyncio.run(BookIntelligenceService(Empty()).build(SearchRequest(title="不存在之书")))
    assert report.existence.status == "无法验证"
    assert report.table_of_contents.value == "未找到"
