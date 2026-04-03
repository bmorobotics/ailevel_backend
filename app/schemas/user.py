from pydantic import BaseModel


class UserProfile(BaseModel):
    id: str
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


class UserProgress(BaseModel):
    streak_days: int
    total_articles_read: int
    articles_this_week: int
    quiz_avg_score: float | None
    words_learned: int
    reading_time_total_min: int
    level_breakdown: dict[str, int]
