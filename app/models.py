from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class VerificationStatus(StrEnum):
    VERIFIED = "已验证"
    PARTIAL = "部分验证"
    UNVERIFIED = "无法验证"
    INFERRED = "AI推测"


class SearchRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    author: str | None = Field(default=None, max_length=120)
    isbn: str | None = Field(default=None, max_length=32)
    publisher: str | None = Field(default=None, max_length=120)
    year: int | None = Field(default=None, ge=1000, le=2100)
    original_title: str | None = Field(default=None, max_length=200)


class Source(BaseModel):
    provider: str
    url: str
    retrieved_at: str
    category: str = "书籍信息"


class EvidenceValue(BaseModel):
    value: Any = None
    status: VerificationStatus = VerificationStatus.UNVERIFIED
    source_indexes: list[int] = Field(default_factory=list)


class Edition(BaseModel):
    title: str
    authors: list[str] = Field(default_factory=list)
    publisher: str | None = None
    published_year: str | None = None
    isbn: str | None = None
    language: str | None = None
    provider: str
    provider_id: str


class BookReport(BaseModel):
    id: int | None = None
    existence: EvidenceValue
    book: dict[str, EvidenceValue]
    author_profile: dict[str, EvidenceValue]
    table_of_contents: EvidenceValue
    editions: list[Edition] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    markdown: str
    created_at: str
