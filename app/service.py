import html
import re
from collections import Counter

from .models import BookReport, Edition, EvidenceValue, SearchRequest, Source, VerificationStatus
from .providers import PublicBookClient, clean_isbn, now_iso


FIELDS = {
    "title": "中文书名", "original_title": "原文书名", "authors": "作者", "translators": "译者",
    "publisher": "出版社", "published": "出版年份", "isbn": "ISBN", "language": "语言", "edition": "版本",
    "pages": "页数", "description": "书籍简介", "subjects": "所属学科", "themes": "核心主题", "audience": "目标读者",
}


class BookIntelligenceService:
    def __init__(self, client: PublicBookClient) -> None:
        self.client = client

    async def build(self, query: SearchRequest) -> BookReport:
        records, sources, warnings = await self.client.search(query)
        candidates = [r for r in records if match_score(r, query) >= 2]
        candidates.sort(key=lambda r: match_score(r, query), reverse=True)
        book = {key: EvidenceValue() for key in FIELDS}
        if not candidates:
            if warnings:
                book["description"] = EvidenceValue(value="；".join(warnings), status=VerificationStatus.UNVERIFIED)
            report = BookReport(existence=EvidenceValue(value="没有公开数据足以确认该书", status=VerificationStatus.UNVERIFIED),
                book=book, author_profile=empty_author(), table_of_contents=EvidenceValue(value="未找到", status=VerificationStatus.UNVERIFIED),
                editions=[], sources=sources, markdown="", created_at=now_iso())
            report.markdown = render_markdown(report)
            return report

        best = candidates[0]
        providers = {r["provider"] for r in candidates if compatible(r, best)}
        existence_status = VerificationStatus.VERIFIED if len(providers) >= 2 or exact_isbn(candidates, query.isbn) else VerificationStatus.PARTIAL
        book["title"] = evidence(query.title or best.get("title"), candidates, "title", sources)
        book["original_title"] = EvidenceValue(value=query.original_title, status=VerificationStatus.PARTIAL if query.original_title else VerificationStatus.UNVERIFIED)
        for key in ("authors", "publisher", "published", "isbn", "language", "edition", "pages", "description", "subjects"):
            book[key] = evidence(best.get(key), candidates, key, sources)
        book["translators"] = EvidenceValue(value=None, status=VerificationStatus.UNVERIFIED)
        book["themes"] = derive_list(book["subjects"], "基于公开学科标签归纳")
        book["audience"] = EvidenceValue(value=None, status=VerificationStatus.UNVERIFIED)
        editions = unique_editions(candidates)
        author_profile = make_author_profile(best, sources)
        report = BookReport(existence=EvidenceValue(value=f"已在 {len(providers)} 个公开数据源找到相符记录", status=existence_status,
                source_indexes=list(range(len(sources)))), book=book, author_profile=author_profile,
            table_of_contents=EvidenceValue(value="未找到", status=VerificationStatus.UNVERIFIED), editions=editions,
            sources=sources, markdown="", created_at=now_iso())
        report.markdown = render_markdown(report)
        return report


def normalize(value) -> str:
    if isinstance(value, list): value = " ".join(str(x) for x in value)
    return re.sub(r"[^\w\u4e00-\u9fff]", "", str(value or "")).casefold()


def match_score(record: dict, query: SearchRequest) -> int:
    title, wanted = normalize(record.get("title")), normalize(query.title)
    score = 3 if title == wanted else (2 if wanted in title or title in wanted else 0)
    if query.author and normalize(query.author) in normalize(record.get("authors")): score += 2
    if query.isbn and clean_isbn(query.isbn) == clean_isbn(str(record.get("isbn") or "")): score += 5
    if query.publisher and normalize(query.publisher) in normalize(record.get("publisher")): score += 1
    if query.year and str(query.year) in str(record.get("published")): score += 1
    return score


def compatible(a: dict, b: dict) -> bool:
    return normalize(a.get("title")) == normalize(b.get("title")) and bool(set(map(normalize, a.get("authors", []))) & set(map(normalize, b.get("authors", []))))


def exact_isbn(records, isbn):
    return bool(isbn and any(clean_isbn(isbn) == clean_isbn(str(r.get("isbn") or "")) for r in records))


def evidence(value, candidates, key, sources):
    if value in (None, "", []): return EvidenceValue()
    agreeing = [r for r in candidates if normalize(r.get(key)) == normalize(value)]
    indexes = sorted({next((i for i, s in enumerate(sources) if s.provider == r["provider"]), -1) for r in agreeing} - {-1})
    status = VerificationStatus.VERIFIED if len({r["provider"] for r in agreeing}) >= 2 else VerificationStatus.PARTIAL
    return EvidenceValue(value=value, status=status, source_indexes=indexes)


def derive_list(subjects, note):
    if not subjects.value: return EvidenceValue()
    values = subjects.value if isinstance(subjects.value, list) else [subjects.value]
    return EvidenceValue(value=values[:5], status=VerificationStatus.INFERRED, source_indexes=subjects.source_indexes)


def unique_editions(records):
    result, seen = [], set()
    for r in records:
        key = (normalize(r.get("title")), normalize(r.get("authors")), clean_isbn(str(r.get("isbn") or "")), r["provider"])
        if key in seen: continue
        seen.add(key)
        result.append(Edition(title=r.get("title") or "未知", authors=r.get("authors", []), publisher=r.get("publisher"),
            published_year=str(r.get("published") or "") or None, isbn=r.get("isbn"), language=r.get("language"), provider=r["provider"], provider_id=r["provider_id"]))
    return result[:30]


def empty_author():
    return {key: EvidenceValue() for key in ("name", "background", "career", "works", "contributions", "influence")}


def make_author_profile(best, sources):
    profile = empty_author()
    if best.get("authors"):
        idx = next((i for i, s in enumerate(sources) if s.provider == best["provider"]), None)
        profile["name"] = EvidenceValue(value=best["authors"], status=VerificationStatus.PARTIAL, source_indexes=[] if idx is None else [idx])
    return profile


def display(value):
    if value in (None, "", []): return "未找到"
    if isinstance(value, list): return "、".join(map(str, value))
    return re.sub(r"<[^>]+>", "", html.unescape(str(value))).strip()


def render_markdown(report: BookReport) -> str:
    lines = ["# 书籍情报与拆书资料包", "", f"> 生成时间：{report.created_at}", f"> 核验结论：{report.existence.status} — {display(report.existence.value)}", "", "## 一、书籍信息", ""]
    for key, label in FIELDS.items():
        field = report.book[key]
        lines.append(f"- **{label}**（{field.status}）：{display(field.value)}{refs(field.source_indexes)}")
    lines += ["", "## 二、作者资料", ""]
    labels = {"name":"姓名", "background":"背景", "career":"职业经历", "works":"代表作品", "contributions":"主要贡献", "influence":"影响力"}
    for key, label in labels.items():
        field = report.author_profile[key]
        lines.append(f"- **{label}**（{field.status}）：{display(field.value)}{refs(field.source_indexes)}")
    lines += ["", "## 三、详细目录", "", f"**{report.table_of_contents.status}**：{display(report.table_of_contents.value)}", "",
        "> 未从本次公开接口响应中找到可验证的章节目录，因此不生成或补写任何篇、章、节。", "", "## 四、版本候选", ""]
    for i, e in enumerate(report.editions, 1):
        lines.append(f"{i}. 《{e.title}》— {display(e.authors)}；{display(e.publisher)}；{display(e.published_year)}；ISBN {display(e.isbn)}；{e.provider} `{e.provider_id}`")
    lines += ["", "## 五、来源", ""]
    for i, source in enumerate(report.sources, 1):
        lines.append(f"{i}. [{source.provider}]({source.url})（获取时间：{source.retrieved_at}；类别：{source.category}）")
    lines += ["", "## 六、给拆书智能体的使用约束", "", "- 仅使用上方资料和来源；不得把“无法验证”或“AI推测”写成事实。", "- 目录显示“未找到”时，不得虚构章节。", "- 遇到多个版本时，先依据作者、语言、ISBN、出版社和年份确认目标版本。"]
    return "\n".join(lines)


def refs(indexes):
    return " " + " ".join(f"[来源{i + 1}]" for i in indexes) if indexes else ""
