# ailevel-backend

AI Level News platformunun FastAPI backend servisi.

Kimlik doğrulama, kişiselleştirilmiş haber feed'i, makale yönetimi, quiz ve kullanıcı profili endpoint'lerini sağlar. ARQ ile asenkron arka plan görevleri çalıştırır.

---

## İçindekiler

- [Teknoloji Yığını](#teknoloji-yığını)
- [Proje Yapısı](#proje-yapısı)
- [Kurulum](#kurulum)
- [Ortam Değişkenleri](#ortam-değişkenleri)
- [Veritabanı Migration](#veritabanı-migration)
- [Çalıştırma](#çalıştırma)
- [API Referansı](#api-referansı)
- [Testler](#testler)
- [Deploy](#deploy)

---

## Teknoloji Yığını

| Katman | Araç |
|--------|------|
| Web Framework | FastAPI (async) + Pydantic v2 |
| Veritabanı | PostgreSQL 15 + SQLAlchemy 2.0 (async) |
| Migration | Alembic |
| Cache / Queue | Redis 7 |
| Task Queue | ARQ (async, Celery değil) |
| Auth | PyJWT ≥ 2.8 + bcrypt |
| HTTP Client | httpx (async) |
| AI | Anthropic Claude (birincil) + OpenAI (yedek) |
| Paket Yönetimi | uv (pip değil) |
| Linting | ruff |
| Monitoring | Sentry + OpenTelemetry (Phase 3+) |

---

## Proje Yapısı

```
backend/
├── app/
│   ├── main.py              # FastAPI uygulaması, lifespan, CORS
│   ├── config.py            # Pydantic Settings (.env okuma)
│   ├── database.py          # Async engine, session factory, Redis
│   ├── models/
│   │   ├── enums.py         # ArticleStatus, CEFRLevel, UserRole
│   │   ├── user.py          # User modeli
│   │   ├── article.py       # Article, ArticleScore, UserInterest
│   │   ├── article_version.py
│   │   ├── reading.py       # UserReadingHistory, Quiz, Vocabulary
│   │   └── teacher.py       # Assignment, AssignmentSubmission
│   ├── schemas/             # Pydantic request/response şemaları
│   ├── api/v1/
│   │   ├── auth.py          # Register, login, refresh, /me
│   │   ├── feed.py          # Kişiselleştirilmiş haber feed'i
│   │   ├── articles.py      # Makale detay, okuma, favori, quiz
│   │   └── users.py         # Profil, seviye, ilgi alanları, ilerleme
│   ├── services/
│   │   ├── llm_service.py   # Claude + OpenAI JSON modu
│   │   ├── cache_service.py # Redis sliding-window rate limit
│   │   └── recommendation.py# SQL tabanlı feed skoru + cursor pagination
│   └── tasks/
│       ├── arq_app.py       # ARQ WorkerSettings + cron tanımları
│       ├── collect_tasks.py # NewsAPI koleksiyon görevi
│       └── simplify_tasks.py# LLM sadeleştirme görevi
├── alembic/                 # Migration dosyaları
├── tests/
│   ├── conftest.py          # Fixtures (engine, db, fake_redis, client)
│   ├── test_health.py
│   ├── test_auth.py
│   ├── test_feed.py
│   ├── test_articles.py
│   ├── test_users.py
│   └── test_scoring.py
├── Dockerfile
├── pyproject.toml
└── .env.example
```

---

## Kurulum

### Gereksinimler

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) (`pip install uv`)
- PostgreSQL 15 çalışıyor
- Redis 7 çalışıyor

### Bağımlılıkları Yükle

```bash
# Üretim bağımlılıkları
uv sync

# Geliştirme bağımlılıkları (test + lint)
uv sync --dev
```

---

## Ortam Değişkenleri

`.env.example` dosyasını kopyalayıp düzenle:

```bash
cp .env.example .env
```

Zorunlu değişkenler:

```bash
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/ailevel_news
REDIS_URL=redis://localhost:6379/0

ANTHROPIC_API_KEY=sk-ant-...
NEWSAPI_KEY=...

JWT_SECRET=<64+ karakterlik rastgele string>
```

JWT secret üretmek için:
```bash
python -c "import secrets; print(secrets.token_hex(64))"
```

---

## Veritabanı Migration

```bash
# Tüm migration'ları uygula
uv run alembic upgrade head

# Migration geçmişini gör
uv run alembic history

# Yeni migration üret (model değişikliği sonrası)
uv run alembic revision --autogenerate -m "açıklama"

# Bir önceki versiyona dön
uv run alembic downgrade -1
```

> **Kural:** Her yeni tablo veya sütun eklemesi için mutlaka `alembic revision --autogenerate` çalıştır. Migration'ları Git'e commit et.

---

## Çalıştırma

### API Sunucusu

```bash
# Geliştirme (hot-reload)
uv run uvicorn app.main:app --reload --port 8000

# Üretim
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

API Docs: http://localhost:8000/docs

### ARQ Worker (arka plan görevler)

```bash
uv run arq app.tasks.arq_app.WorkerSettings
```

Worker şu görevleri çalıştırır:

| Görev | Çalışma Sıklığı | Açıklama |
|-------|----------------|---------|
| `collect_newsapi` | Her 10 dakika | NewsAPI'den haberler çeker |
| `refresh_scores` | Saatlik | `article_scores` günceller |
| `archive_old_articles` | Gece 02:00 | 7 günden eski makaleleri arşivler |

### Docker ile

```bash
# Sadece bağımlılıklar (db + redis)
docker compose -f ../infra/docker-compose.yml up db redis

# Tüm servisler
docker compose -f ../infra/docker-compose.yml up --build
```

---

## API Referansı

Base URL: `http://localhost:8000/api/v1`

### Auth

| Method | Endpoint | Açıklama |
|--------|----------|---------|
| POST | `/auth/register` | Kullanıcı kaydı |
| POST | `/auth/login` | Giriş → access + refresh token |
| POST | `/auth/refresh` | Token yenile |
| POST | `/auth/logout` | Çıkış |
| GET  | `/auth/me` | Mevcut kullanıcı bilgisi |

**Register örneği:**
```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "StrongPass1!",
    "cefr_level": "B1",
    "interests": ["technology", "science"]
  }'
```

**Response:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer"
}
```

### Feed

```
GET /feed?level=B1&topic=science&cursor=<token>&limit=20
GET /feed/trending
GET /feed/fresh
```

**Feed item örneği:**
```json
{
  "items": [
    {
      "id": "550e8400-...",
      "title": "Scientists Find New Species",
      "topic": "science",
      "image_url": "https://cdn.ailevel.news/...",
      "published_at": "2026-04-02T10:30:00Z",
      "source_name": "BBC News",
      "available_levels": ["A1", "B1", "C1"],
      "reading_time_min": 3,
      "is_read": false,
      "is_favorite": false
    }
  ],
  "next_cursor": "eyJzY29yZSI6MC44N30"
}
```

Cursor: `base64({"score": 0.87, "id": "uuid"})` — offset pagination yok, O(1) scroll.

### Makaleler

```
GET    /articles/{id}?level=B1
POST   /articles/{id}/read
POST   /articles/{id}/favorite
DELETE /articles/{id}/favorite
GET    /articles/{id}/quiz?level=B1
POST   /articles/{id}/quiz/submit
```

### Kullanıcı

```
GET  /users/me/profile
PUT  /users/me/profile
PUT  /users/me/level
GET  /users/me/interests
PUT  /users/me/interests
GET  /users/me/progress
GET  /users/me/favorites
GET  /users/me/history
GET  /users/me/streak
```

---

## Testler

### Kurulum

Test için PostgreSQL gereklidir (SQLite PG'ye özgü tipleri desteklemez).

```bash
# Test DB oluştur (bir kez)
createdb ailevel_test
```

### Çalıştır

```bash
# Tüm testler
uv run pytest tests/ -v

# Belirli dosya
uv run pytest tests/test_auth.py -v

# Test adına göre filtrele
uv run pytest -k "test_login" -v

# Coverage raporu
uv run pytest tests/ --cov=app --cov-report=term-missing
```

Özel `TEST_DATABASE_URL` için:

```bash
TEST_DATABASE_URL="postgresql+asyncpg://user:pass@localhost:5432/ailevel_test" \
  uv run pytest tests/ -v
```

### Test Yapısı

| Dosya | Kapsam |
|-------|--------|
| `test_health.py` | Health check, CORS, 404 |
| `test_auth.py` | Register, login, token, /me |
| `test_feed.py` | Feed, filtreler, cursor, Redis cache |
| `test_articles.py` | Makale detay, okuma, favori, quiz |
| `test_users.py` | Profil, seviye, ilgi alanları, ilerleme |
| `test_scoring.py` | Cursor encode/decode birimi |

**Fixture tasarımı:** Her test fonksiyonu temiz tablolarla başlar (function-scoped engine). Redis için `fakeredis` kullanılır — gerçek Redis gerekmez.

### Lint & Format

```bash
uv run ruff check --fix .
uv run ruff format .
```

---

## Deploy

### Docker (önerilen)

```dockerfile
# Multi-stage build zaten Dockerfile'da tanımlı
docker build -t ailevel-backend:latest .
docker run -p 8000:8000 --env-file .env ailevel-backend:latest
```

### AWS ECS

1. ECR repository oluştur:
```bash
aws ecr create-repository --repository-name ailevel-backend
```

2. Image tag'le ve push et:
```bash
aws ecr get-login-password | docker login --username AWS --password-stdin <ECR_URL>
docker tag ailevel-backend:latest <ECR_URL>/ailevel-backend:latest
docker push <ECR_URL>/ailevel-backend:latest
```

3. ECS Task Definition güncelle (CPU: 512, Memory: 1024 minimum önerilir)

4. Migration'ı ECS Run Task olarak çalıştır:
```bash
aws ecs run-task --cluster ailevel --task-definition ailevel-migration
```

### GCP Cloud Run

```bash
gcloud run deploy ailevel-backend \
  --image gcr.io/PROJECT_ID/ailevel-backend:latest \
  --platform managed \
  --region europe-west1 \
  --set-env-vars "ENVIRONMENT=production,DATABASE_URL=..." \
  --min-instances 1 \
  --max-instances 10
```

### Ortam Kontrol Listesi (Üretim)

- [ ] `JWT_SECRET` 64+ karakterlik rastgele string
- [ ] `ENVIRONMENT=production` (Swagger UI gizlenir)
- [ ] `SENTRY_DSN` ayarlı (hata takibi)
- [ ] `ALLOWED_ORIGINS` production domain'i içeriyor
- [ ] `DATABASE_URL` SSL parametresi: `?ssl=require`
- [ ] Redis şifre korumalı
- [ ] ARQ worker en az 1 instance çalışıyor
