from datetime import date

from pydantic import BaseModel, Field


class SourceDocument(BaseModel):
    source_document: str
    document_title: str
    topic: str
    version: int
    effective_date: date
    priority: int
    text: str


class Chunk(BaseModel):
    source_document: str
    document_title: str
    section: str
    topic: str
    version: int
    effective_date: date
    priority: int
    chunk_index: int
    text: str


class RetrievedChunk(Chunk):
    score: float


class Citation(BaseModel):
    document: str
    section: str


class RetrievalHit(BaseModel):
    """Safe debug payload for retrieved evidence (no vectors or SDK objects)."""

    document: str
    section: str
    score: float
    version: int
    effective_date: date
    text: str


class Answer(BaseModel):
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    grounded: bool
    retrieval: list[RetrievalHit] | None = None


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class AskResponse(Answer):
    pass
