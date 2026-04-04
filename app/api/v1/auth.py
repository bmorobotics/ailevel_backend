from datetime import datetime, timedelta, timezone

import bcrypt
import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.article import UserInterest
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


# ── Helpers ────────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def create_token(data: dict, expires_delta: timedelta) -> str:
    payload = {**data, "exp": datetime.now(timezone.utc) + expires_delta}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


def _make_tokens(user_id: str, token_version: int = 1) -> TokenResponse:
    access = create_token(
        {"sub": user_id, "type": "access", "tok_ver": token_version},
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    refresh = create_token(
        {"sub": user_id, "type": "refresh", "tok_ver": token_version},
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    return TokenResponse(access_token=access, refresh_token=refresh)


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        cefr_level=user.cefr_level,
        role=user.role,
        streak_days=user.streak_days or 0,
        avatar_url=user.avatar_url,
        has_password=user.password_hash is not None,
        has_google=user.google_id is not None,
        reading_goal_daily=user.reading_goal_daily,
        notification_hour=user.notification_hour,
    )


async def require_auth(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    token = auth.split(" ", 1)[1]
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise ValueError("Not an access token")
        user_id = payload.get("sub")
        tok_ver = payload.get("tok_ver", 1)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if user.token_version != tok_ver:
        raise HTTPException(status_code=401, detail="Session expired, please log in again")
    return user


# ── Register / Login ───────────────────────────────────────────────────────

@router.post("/register", response_model=TokenResponse)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        cefr_level=body.cefr_level,
        reading_goal_daily=body.reading_goal_daily,
    )
    db.add(user)
    await db.flush()

    for topic in body.interests:
        db.add(UserInterest(user_id=user.id, topic=topic))

    await db.commit()
    await db.refresh(user)
    resp = _make_tokens(str(user.id), user.token_version)
    resp.is_new_user = True
    return resp


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(User).where(User.email == body.email, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return _make_tokens(str(user.id), user.token_version)


@router.post("/google", response_model=TokenResponse)
async def google_login(body: GoogleLoginRequest, db: AsyncSession = Depends(get_db)):
    """Google ID token ile giriş / kayıt."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": body.id_token},
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid Google token")

    data = resp.json()
    google_id = data.get("sub")
    email = data.get("email")
    name = data.get("name")
    picture = data.get("picture")

    if not google_id or not email:
        raise HTTPException(status_code=401, detail="Google token missing required fields")

    # Mevcut kullanıcıyı google_id veya email ile bul
    result = await db.execute(
        select(User).where(User.google_id == google_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()

    is_new = False
    if not user:
        # Email ile bul (Google ile aynı hesabı birleştir)
        result = await db.execute(
            select(User).where(User.email == email, User.deleted_at.is_(None))
        )
        user = result.scalar_one_or_none()
        if user:
            user.google_id = google_id
            if not user.avatar_url and picture:
                user.avatar_url = picture
        else:
            user = User(
                email=email,
                google_id=google_id,
                full_name=name,
                avatar_url=picture,
                password_hash=None,
            )
            db.add(user)
            is_new = True

    await db.commit()
    await db.refresh(user)
    resp = _make_tokens(str(user.id), user.token_version)
    resp.is_new_user = is_new
    return resp


# ── Password Management ────────────────────────────────────────────────────

@router.post("/change-password")
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await require_auth(request, db)

    if user.password_hash:
        # Mevcut şifre doğrulama zorunlu
        if not body.old_password or not verify_password(body.old_password, user.password_hash):
            raise HTTPException(status_code=401, detail="Current password is incorrect")
    # Google-only kullanıcı şifre ekliyor (old_password gereksiz)

    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # Tüm oturumları geçersiz kıl
    await db.commit()
    return _make_tokens(str(user.id), user.token_version)


@router.post("/forgot-password")
async def forgot_password(body: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    """Şifre sıfırlama maili gönder. SMTP yapılandırılınca aktif olur."""
    result = await db.execute(
        select(User).where(User.email == body.email, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    # Kullanıcı bulunsun ya da bulunmasın aynı mesajı dön (güvenlik)
    if user and user.password_hash:
        # TODO: Redis'e reset token kaydet + email gönder
        pass
    return {"message": "If this email exists, a reset link has been sent."}


@router.post("/reset-password")
async def reset_password(body: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    """TODO: Redis'ten token doğrula ve şifreyi güncelle."""
    raise HTTPException(status_code=501, detail="Email reset not configured yet")


# ── Session Management ─────────────────────────────────────────────────────

@router.post("/logout-all")
async def logout_all(request: Request, db: AsyncSession = Depends(get_db)):
    """Tüm cihazlardan çıkış yap — token_version artır."""
    user = await require_auth(request, db)
    user.token_version += 1
    await db.commit()
    return {"message": "Logged out from all devices"}


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    try:
        payload = decode_token(body.refresh_token)
        if payload.get("type") != "refresh":
            raise ValueError
        user_id = payload["sub"]
        tok_ver = payload.get("tok_ver", 1)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user or user.token_version != tok_ver:
        raise HTTPException(status_code=401, detail="Session expired")
    return _make_tokens(user_id, user.token_version)


@router.post("/logout")
async def logout():
    return {"message": "Logged out"}


@router.get("/me", response_model=UserResponse)
async def me(request: Request, db: AsyncSession = Depends(get_db)):
    user = await require_auth(request, db)
    return _user_response(user)
