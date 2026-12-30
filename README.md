# JobBoot SaaS

Bilingual (FR/EN) job discovery, scoring, AI application tailoring (Gemini / OpenAI), and Chrome MV3 autofill SaaS platform.

> **Repository layout:** The full application lives inside [`JobBoot-main/`](./JobBoot-main/). See [`JobBoot-main/README.md`](./JobBoot-main/README.md) for setup, local dev, extension installation, and tests, and [`JobBoot-main/docs/system-design.md`](./JobBoot-main/docs/system-design.md) for architecture and hardening details.

## Quick Start

```powershell
cd JobBoot-main
.\start_dev.ps1
```

## Components

- `JobBoot-main/backend/` — FastAPI multi-tenant API, SQLAlchemy (SQLite / PostgreSQL), Celery, Stripe billing (monthly & annual), JWT + MFA TOTP auth
- `JobBoot-main/frontend/` — Next.js 15 + Tailwind CSS (FR/EN landing, ATS match checker, dashboard, owner admin)
- `JobBoot-main/job_scraper/` — Multi-source scraper (13+ FR/global boards & ATS), deduplication, scoring
- `JobBoot-main/extension/` — Chrome MV3 autofill extension (Lever, Greenhouse, Ashby, WTTJ, LinkedIn)
- `JobBoot-main/tests/` — pytest suite
