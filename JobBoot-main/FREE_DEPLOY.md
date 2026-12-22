# Free 24/7 Deploy (€0/month — Neon + Koyeb/Render + Vercel)

No Linux server, no Nginx, no Certbot.

## 1. Database — Neon (€0, 24/7)
1. Go to https://neon.tech → Create a free project.
2. Copy the `postgresql://...` connection string.

## 2. Backend — Koyeb (€0, 24/7 always-on) or Render (€0)
- **Koyeb** (recommended, doesn't sleep): Create Web Service → GitHub repo → Dockerfile `JobBoot-main/backend/Dockerfile` (Build context: `JobBoot-main`, build arg `INSTALL_PLAYWRIGHT=false`).
- **Render** (alternative): New → Blueprint → selects `JobBoot-main/render.yaml`. (To keep Render awake 24/7, add a free https://uptimerobot.com HTTP monitor on `https://<your-render-url>/api/health` every 10 min.)

Set these environment variables on the backend:
- `ENVIRONMENT=production`
- `TRUST_PROXY_HEADERS=true`
- `COOKIE_SAMESITE=none` *(required because Vercel and Koyeb/Render are different domains)*
- `DATABASE_URL=<your Neon postgresql:// URL>`
- `JWT_SECRET=<random 32+ char string>`
- `OWNER_EMAIL=<your email>`
- `FRONTEND_URL=https://<your-app>.vercel.app`
- `CORS_ORIGINS=https://<your-app>.vercel.app`
- Optional: `GEMINI_API_KEY=...`, `STRIPE_SECRET_KEY=...`, `STRIPE_WEBHOOK_SECRET=...`, `STRIPE_PRICE_PRO=...`, `STRIPE_PRICE_TURBO=...`

## 3. Frontend — Vercel (€0, 24/7)
1. Go to https://vercel.com → Import GitHub repo.
2. Set **Root Directory** to `JobBoot-main/frontend`.
3. Add environment variable:
   - `NEXT_PUBLIC_API_URL=https://<your-koyeb-or-render-url>`
4. Click **Deploy**.
5. Copy your `https://<your-app>.vercel.app` URL back into `FRONTEND_URL` and `CORS_ORIGINS` on the backend.
