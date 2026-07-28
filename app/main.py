import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .database import ReportStore
from .models import BookReport, SearchRequest
from .providers import PublicBookClient
from .service import BookIntelligenceService


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.book_client = PublicBookClient()
    default_database = "/tmp/books.db" if os.getenv("VERCEL") else "data/books.db"
    app.state.store = ReportStore(os.getenv("DATABASE_PATH", default_database))
    yield
    await app.state.book_client.close()


app = FastAPI(title="书籍情报与拆书资料包生成器", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


def get_service() -> BookIntelligenceService:
    return BookIntelligenceService(app.state.book_client)


@app.get("/", response_class=HTMLResponse)
async def home():
    with open("static/index.html", encoding="utf-8") as file:
        return file.read()


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/reports", response_model=BookReport)
async def create_report(query: SearchRequest, service: BookIntelligenceService = Depends(get_service)):
    report = await service.build(query)
    payload = report.model_dump(mode="json")
    report.id = app.state.store.save(query.model_dump(mode="json"), payload)
    return report


def load_report(report_id: int) -> dict:
    report = app.state.store.get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="资料包不存在")
    report["id"] = report_id
    return report


@app.get("/api/reports/{report_id}", response_model=BookReport)
async def get_report(report_id: int):
    return load_report(report_id)


@app.get("/api/reports/{report_id}/export.md")
async def export_markdown(report_id: int):
    report = load_report(report_id)
    return Response(
        report["markdown"],
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="book-report-{report_id}.md"'},
    )


@app.get("/api/reports/{report_id}/export.json")
async def export_json(report_id: int):
    return JSONResponse(
        load_report(report_id),
        headers={"Content-Disposition": f'attachment; filename="book-report-{report_id}.json"'},
    )
