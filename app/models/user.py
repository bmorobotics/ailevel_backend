import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import CEFRLevel, UserRole


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    reading_goal_daily: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    notification_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    cefr_level: Mapped[CEFRLevel] = mapped_column(
        String(2), nullable=False, default=CEFRLevel.B1
    )
    role: Mapped[UserRole] = mapped_column(
        String(16), nullable=False, default=UserRole.STUDENT
    )
    streak_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_active: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fcm_token: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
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
    interests: Mapped[list["UserInterest"]] = relationship(  # noqa: F821
        "UserInterest", back_populates="user", cascade="all, delete-orphan"
    )
    reading_history: Mapped[list["UserReadingHistory"]] = relationship(  # noqa: F821
        "UserReadingHistory", back_populates="user", cascade="all, delete-orphan"
    )
    assignments_created: Mapped[list["Assignment"]] = relationship(  # noqa: F821
        "Assignment", back_populates="teacher", foreign_keys="Assignment.teacher_id"
    )
    assignment_submissions: Mapped[list["AssignmentSubmission"]] = relationship(  # noqa: F821
        "AssignmentSubmission",
        back_populates="student",
        foreign_keys="AssignmentSubmission.student_id",
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email}>"


# Import here to avoid circular references — models reference each other via strings
from app.models.article import UserInterest  # noqa: E402, F401
from app.models.reading import UserReadingHistory  # noqa: E402, F401
from app.models.teacher import Assignment, AssignmentSubmission  # noqa: E402, F401
