import uuid

from pydantic import BaseModel


class UserProfile(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    avatar_url: str | None
    cefr_level: str
    role: str
    streak_days: int

    class Config:
        from_attributes = True


class UpdateProfile(BaseModel):
    full_name: str | None = None
    avatar_url: str | None = None


class UpdateLevel(BaseModel):
    cefr_level: str


class InterestUpdate(BaseModel):
    topics: list[str]

    def model_post_init(self, __context):
        if len(self.topics) < 1:
            raise ValueError("Select at least 1 interest")


class ReadingGoalUpdate(BaseModel):
    reading_goal_daily: int  # 1 | 2 | 5 | 10


class NotificationUpdate(BaseModel):
    notification_hour: int | None  # 0-23 or None to disable


class UserProgress(BaseModel):
    streak_days: int
    total_articles_read: int
    articles_this_week: int
    quiz_avg_score: float | None
    words_learned: int
    reading_time_total_min: int
    level_breakdown: dict[str, int]
