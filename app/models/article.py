import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import ArticleStatus


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_url: Mapped[str] = mapped_column(String(2048), unique=True, nullable=False, index=True)
    url_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    source_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    topic: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    title_original: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_original: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    status: Mapped[ArticleStatus] = mapped_column(
        String(16), nullable=False, default=ArticleStatus.PENDING, index=True
    )
    available_levels: Mapped[list[str] | None] = mapped_column(ARRAY(String(2)), nullable=True)
    word_count_original: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    score: Mapped["ArticleScore | None"] = relationship(
        "ArticleScore", back_populates="article", uselist=False, cascade="all, delete-orphan"
    )
    versions: Mapped[list["ArticleVersion"]] = relationship(  # noqa: F821
        "ArticleVersion", back_populates="article", cascade="all, delete-orphan"
    )
    reading_history: Mapped[list["UserReadingHistory"]] = relationship(  # noqa: F821
        "UserReadingHistory", back_populates="article"
    )
    quizzes: Mapped[list["Quiz"]] = relationship(  # noqa: F821
        "Quiz", back_populates="article", cascade="all, delete-orphan"
    )
    assignments: Mapped[list["Assignment"]] = relationship(  # noqa: F821
        "Assignment", back_populates="article"
    )

    def __repr__(self) -> str:
        return f"<Article id={self.id} topic={self.topic} status={self.status}>"


class ArticleScore(Base):
    __tablename__ = "article_scores"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    article_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("articles.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    # Individual score components — stored as 0.0000 – 1.0000
    recency_score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    engagement_score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    relevance_score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    global_score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True, index=True)
    recalculated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationship
    article: Mapped["Article"] = relationship("Article", back_populates="score")

    def __repr__(self) -> str:
        return f"<ArticleScore article_id={self.article_id} global={self.global_score}>"


class UserInterest(Base):
    __tablename__ = "user_interests"

    __table_args__ = (
        UniqueConstraint("user_id", "topic", name="uq_user_interests_user_topic"),
        CheckConstraint("weight >= 0.00 AND weight <= 1.00", name="ck_user_interests_weight"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic: Mapped[str] = mapped_column(String(64), nullable=False)
    weight: Mapped[float] = mapped_column(Numeric(3, 2), nullable=False, default=0.50)

    # Relationship
    user: Mapped["User"] = relationship("User", back_populates="interests")  # noqa: F821

    def __repr__(self) -> str:
        return f"<UserInterest user_id={self.user_id} topic={self.topic} weight={self.weight}>"


from app.models.article_version import ArticleVersion  # noqa: E402, F401
from app.models.reading import Quiz, UserReadingHistory  # noqa: E402, F401
from app.models.teacher import Assignment  # noqa: E402, F401
from app.models.user import User  # noqa: E402, F401
