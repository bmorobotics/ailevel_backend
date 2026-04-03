import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import CEFRLevel


class ArticleVersion(Base):
    __tablename__ = "article_versions"

    __table_args__ = (
        UniqueConstraint("article_id", "cefr_level", name="uq_article_versions_article_level"),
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
    cefr_level: Mapped[CEFRLevel] = mapped_column(String(2), nullable=False, index=True)
    title_simplified: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_simplified: Mapped[str | None] = mapped_column(Text, nullable=True)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_model_used: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    prompt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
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
    article: Mapped["Article"] = relationship("Article", back_populates="versions")  # noqa: F821

    def __repr__(self) -> str:
        return f"<ArticleVersion article_id={self.article_id} level={self.cefr_level}>"


# deferred import to avoid circular
from uuid import UUID  # noqa: E402, F401

from sqlalchemy.dialects.postgresql import UUID  # noqa: E402, F811

from app.models.article import Article  # noqa: E402, F401
