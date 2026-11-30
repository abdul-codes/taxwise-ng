from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api._routes.deps import session_dep
from core.db.models import Chunk, Document
from core.text import strip_header

router = APIRouter()


class SectionSummary(BaseModel):
    section_key: str
    section_number: str
    section_title: str | None
    part: str | None
    chapter: str | None


class DocumentSummary(BaseModel):
    short_name: str
    act_name: str
    year: int
    effective_date: date | None
    source_version: str
    sections: list[SectionSummary]


class SourcesResponse(BaseModel):
    documents: list[DocumentSummary]


class SectionDetail(BaseModel):
    section_key: str
    short_name: str
    act_name: str
    source_version: str
    section_number: str
    section_title: str | None
    part: str | None
    chapter: str | None
    page_start: int
    page_end: int
    content: str


@router.get("/sources")
def sources(session: Annotated[Session, Depends(session_dep)]) -> SourcesResponse:
    documents = session.scalars(select(Document).order_by(Document.id)).all()
    first_chunk = func.min(Chunk.chunk_index)
    rows = session.execute(
        select(
            Chunk.document_id,
            Chunk.section_key,
            Chunk.section_number,
            Chunk.section_title,
            Chunk.part,
            Chunk.chapter,
        )
        .group_by(
            Chunk.document_id,
            Chunk.section_key,
            Chunk.section_number,
            Chunk.section_title,
            Chunk.part,
            Chunk.chapter,
        )
        .order_by(Chunk.document_id, first_chunk)
    )
    sections: dict[int, list[SectionSummary]] = {}
    for document_id, *fields in rows:
        sections.setdefault(document_id, []).append(
            SectionSummary(
                section_key=fields[0],
                section_number=fields[1],
                section_title=fields[2],
                part=fields[3],
                chapter=fields[4],
            )
        )
    return SourcesResponse(
        documents=[
            DocumentSummary(
                short_name=d.short_name,
                act_name=d.act_name,
                year=d.year,
                effective_date=d.effective_date,
                source_version=d.source_version,
                sections=sections.get(d.id, []),
            )
            for d in documents
        ]
    )


@router.get("/sections/{section_key}")
def section(section_key: str, session: Annotated[Session, Depends(session_dep)]) -> SectionDetail:
    rows = session.execute(
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.section_key == section_key)
        .order_by(Chunk.chunk_index)
    ).all()
    if not rows:
        raise HTTPException(404, "Section not found")
    first, document = rows[0]
    chunks = [chunk for chunk, _ in rows]
    return SectionDetail(
        section_key=section_key,
        short_name=document.short_name,
        act_name=document.act_name,
        source_version=document.source_version,
        section_number=first.section_number,
        section_title=first.section_title,
        part=first.part,
        chapter=first.chapter,
        page_start=min(c.page_start for c in chunks),
        page_end=max(c.page_end for c in chunks),
        content="\n".join(strip_header(c.content) for c in chunks),
    )
