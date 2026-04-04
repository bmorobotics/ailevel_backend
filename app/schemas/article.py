import uuid
from datetime import datetime

from pydantic import BaseModel


class ArticleContent(BaseModel):
    level: str
    title: str
    body: str
    word_count: int | None = None


class ArticleListItem(BaseModel):
    id: uuid.UUID
    title: str
    summary: str | None = None
    topic: str | None = None
    image_url: str | None = None
    published_at: datetime | None = None
    source_name: str | None = None
    available_levels: list[str] = []
    reading_time_min: int = 3
    is_read: bool = False
    is_favorite: bool = False

    class Config:
        from_attributes = True


class ArticleDetail(BaseModel):
    id: uuid.UUID
    content: ArticleContent
    topic: str | None = None
    image_url: str | None = None
    source_url: str
    source_name: str | None = None
    published_at: datetime | None = None
    available_levels: list[str] = []
    reading_time_min: int = 3
    is_favorite: bool = False

    class Config:
        from_attributes = True


class FeedResponse(BaseModel):
    items: list[ArticleListItem]
    next_cursor: str | None = None


class ReadProgressRequest(BaseModel):
    level: str
    read_percentage: float = 0.0
    duration_sec: int = 0


class QuizSubmitRequest(BaseModel):
    answers: list[int]
