import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import CEFRLevel


class UserReadingHistory(Base):
    __tablename__ = "user_reading_history"

    __table_args__ = (
        UniqueConstraint(
            "user_id", "article_id", name="uq_reading_history_user_article"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    article_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("articles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cefr_level_read: Mapped[CEFRLevel | None] = mapped_column(String(2), nullable=True)
    read_duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    read_percentage: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quiz_score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_reread: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="reading_history")  # noqa: F821
    article: Mapped["Article"] = relationship("Article", back_populates="reading_history")  # noqa: F821

    def __repr__(self) -> str:
        return f"<UserReadingHistory user_id={self.user_id} article_id={self.article_id}>"


class Vocabulary(Base):
    __tablename__ = "vocabulary"

    __table_args__ = (
        UniqueConstraint("word", "cefr_level", name="uq_vocabulary_word_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    word: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    cefr_level: Mapped[CEFRLevel] = mapped_column(String(2), nullable=False, index=True)
    definition: Mapped[str | None] = mapped_column(Text, nullable=True)
    example_sentence: Mapped[str | None] = mapped_column(Text, nullable=True)
    turkish_meaning: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<Vocabulary word={self.word} level={self.cefr_level}>"


class Quiz(Base):
    __tablename__ = "quizzes"

    __table_args__ = (
        UniqueConstraint("article_id", "cefr_level", name="uq_quizzes_article_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    article_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("articles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cefr_level: Mapped[CEFRLevel] = mapped_column(String(2), nullable=False)
    # JSONB array of question objects: [{question, options, correct_index, explanation}]
    questions: Mapped[dict] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationship
    article: Mapped["Article"] = relationship("Article", back_populates="quizzes")  # noqa: F821

    def __repr__(self) -> str:
        return f"<Quiz article_id={self.article_id} level={self.cefr_level}>"


from app.models.article import Article  # noqa: E402, F401
from app.models.user import User  # noqa: E402, F401
