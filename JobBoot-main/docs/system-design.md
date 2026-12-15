# JobBoot — System Design (1 page)

_Mis à jour : correctifs proactifs stockage/queues/load-test appliqués. Principe : **fixer sur métriques, pas par anticipation.**

## Architecture actuelle

```
Browser / Extension Chrome
        │  HTTPS (cookie httpOnly ou Bearer / X-Extension-Key)
        ▼
     nginx ──► Frontend Next.js (:3000, statique)
        │
        └──► Backend FastAPI (:8000) ──stateless──► Postgres 16 (source de vérité)
                    │  APIs externes : Stripe, Gemini/OpenAI, SMTP, sources scraping
                    ├──► Redis (rate-limit distribué + broker Celery)
                    ├──► Celery worker "default" (emails applicatifs)
                    ├──► Celery worker "scraping" (Playwright, concurrence 2)
                    └──► Stockage CV : S3/MinIO si S3_BUCKET, sinon disque local
```

Compose de prod : `db` (Postgres + backups quotidiens), `redis`, `backend`, `celery`, `celery-scraper`, `frontend`, `nginx` (+ `minio` sous profil `storage`).

## Flux critiques

1. **Auth** : register/login → JWT (7 j, `pv` = version mot de passe) en cookie httpOnly ;
   le `password_version` révoque les sessions après reset. Extension : clé dédiée rotatable.
2. **Discovery** : quota → run `queued` → Celery (queue `scraping`) → 13 scrapers + WebSearch
   → dédup → scoring → persist (hash unique par user). Sans Redis : synchrone (dev).
3. **Tailor** : quota `ai_tailor` → génération IA (fallback template) → PDF à la volée.
4. **Freshness** : `POST /api/jobs/check-freshness` re-vérifie les URLs (conservateur :
   403/réseau ne ferme jamais une offre).

## Goulots — déclencheurs et fixes

| # | Goulot | Déclencheur (métrique) | Fix | Statut |
|---|---|---|---|---|
| 1 | SQLite mono-écriture | > ~20 users concurrents | Postgres (`DATABASE_URL`, déjà en compose) | ✅ fait |
| 2 | Scraping affame l'API | Latence queue scraping | Worker dédié + queue `scraping` séparée | ✅ fait |
| 3 | CVs sur disque local | 2ᵉ réplica backend | S3/MinIO (`S3_BUCKET`), `s3://` en base, fallback local | ✅ fait |
| 4 | 1 process uvicorn | CPU > 70 % soutenu | N réplicas derrière nginx (stateless ⇒ libre) | À déclencher |
| 5 | Coût/limites IA | 429 Gemini, coût /user | Cache génération par (job, hash profil) | À déclencher |
| 6 | Croissance `usage_events` | > 10M lignes, quotas lents | Archivage/partition mensuelle | À déclencher |
| 7 | Extensions Chrome multi-ATS | — | Déjà géré côté extension (autofill) | ✅ |

## Échelle cible

- **< 1k users** : 1 hôte, compose actuel, Postgres managé + backups, Sentry vérifié.
- **1k–10k** : S3 actif, 2+ réplicas backend, workers scraping sur machines dédiées, CDN frontend.
- **10k+** : queues par source avec priorités payantes, cache lectures, réplica lecture Postgres si besoin.

## Tests de charge

```bash
# Local rapide (venv projet, serveur déjà lancé) :
python loadtest/quick_load.py            # 10 workers × 10 req, p50/p95/p99

# Staging avec k6 (relever le rate-limit sur l'instance de test !) :
RATE_LIMIT_REQUESTS_PER_MINUTE=100000    # côté backend staging uniquement
k6 run -e BASE_URL=https://staging.example.com -e TOKEN=<jwt> loadtest/k6_jobs.js
```

Le rate-limit (120 req/min/IP par défaut, Redis si configuré) borne les tests
mono-IP : sans relèvement sur staging, k6 mesurera le 429, pas le backend.
Seuils k6 : p95 `/api/jobs` < 500 ms à 50 VU, taux d'erreur < 1 %.

**Limite mesurée (2026-12-15, dev SQLite, 1 process)** : 50 VU × 100 req =
5 000 req, 0 erreur, 132 RPS, p95 555 ms. À 100 VU : épuisement du pool de
connexions par défaut (5+10, timeout 30 s) → pool rendu explicite et
configurable (`DB_POOL_SIZE`/`DB_MAX_OVERFLOW`, défaut 10+20, `pool_pre_ping`).
La limite suivante sera l'écriture SQLite — d'où Postgres avant tout scale.

## Durcissement 2026-12-15 (securite + perf)

- **Headers**: middleware FastAPI (nosniff, DENY, Referrer/Permissions/COOP,
  CSP API `default-src 'none'`, HSTS en prod/https, no-store sur /api/auth/*)
  + CSP/headers Next.js + nginx (gzip, limit_req par zone, bloc HTTPS commente
  pret a activer avec ./certs).
- **SSRF**: `url_guard.validate_public_url` (scheme/port/IP privees/DNS) sur le
  freshness check � redirects verifies a chaque saut � et sur l'enrichissement
  web-search (miroir dans `job_scraper/utils.py`).
- **Cles d'extension**: hash SHA-256 en base, clair retourne une seule fois
  (register/rotation), indice suffixe dans l'UI. Migration auto au boot.
- **Login**: throttling persistant par email (10/15 min) et IP (30/15 min),
  verification factice anti-enumeration, journal `audit_events`
  (login, reset, rotation, plan admin, suppression de compte).
- **Perf**: index composites (jobs user/score/date, applications, usage,
  runs, login_attempts, audit), usage summary en 1 GROUP BY, agregats admin
  SQL + pagination, pagination applications, cache 300 s sur /billing/plans,
  GZipMiddleware, WAL SQLite en dev, recherche dashboard 100 % serveur.
- **Freshness**: tache Celery beat nocturne (`jobboot.check_freshness_all`,
  03:17 UTC, queue scraping, service `celery-beat` mono-instance) + bouton
  dashboard. Suppression de compte RGPD `DELETE /api/auth/me`.
- **Supply chain**: `pip-audit` + `npm audit --audit-level=high` en CI
  (0 vuln au 2026-12-15, override postcss), Dependabot hebdomadaire.

## Suite de durcissement 2026-12-15 (produit + ops)

- **Veille quotidienne + digest** : tache Celery beat 07:13 UTC
  (`jobboot.scheduled_discovery_all`, queue scraping) � respecte le quota
  scraping du plan, skip sans CV ou digest desactive
  (`candidate_profiles.daily_digest_enabled`, toggle profil), email des
  nouveautes (dry-run sans SMTP).
- **Cache tailor** : generations IA mises en cache par (job, questions, lang,
  fingerprint profil) 7 j (`tailor_cache`) � un rejeu identique ne reconsomme
  pas de quota ; un payload different consomme normalement.
- **Comptes** : verification email (token 24 h usage unique, soft � banniere
  dashboard + renvoi), changement mot de passe / email (revoque les autres
  sessions via password_version, nouveau token emis sur l'appareil courant),
  suppression d'offre `DELETE /api/jobs/{id}`.
- **MFA TOTP** : secret base32 + otpauth, codes de secours usage unique
  (hashes), anti-rejeu par compteur, etape login 2 temps (jeton `typ=mfa`
  5 min jamais accepte comme token d'acces).
- **Sessions revocables** : `user_sessions` (jti, IP, UA, last_seen) creees a
  chaque login/register ; logout revoque vraiment, liste des appareils +
  revocation unitaire dans le profil. Les tokens legacy sans jti/session
  restent accepts jusqu'a expiration (meme caveat que pv).
- **Observabilite** : `/api/health/ready` (DB + Redis), `/metrics`
  Prometheus (instrumentator � verifie en test), `X-Request-ID` sur chaque
  reponse. Alerting : brancher Sentry (DSN) + scraper /metrics et alerter
  sur 5xx / latence p95 / echecs de tache beat.
- **Analytics first-party** : agregats admin depuis `audit_events`
  (`GET /api/admin/analytics`) � aucun tracker tiers.
- **Stripe dunning** : `invoice.payment_failed` -> past_due + email (une fois
  par bascule), `invoice.paid` -> retour active.
- **SEO** : OpenGraph/Twitter en metadata, `sitemap.xml` + `robots.txt`
  (Next metadata routes), `NEXT_PUBLIC_SITE_URL` pour l'URL canonique.
- **Migrations** : Alembic amorce (`backend/alembic`, migration initiale
  0001 = create_all historique). Bases existantes : `alembic stamp head`
  apres demarrage applicatif ; nouveaux schemas via `alembic revision`.
- **Backups** : dumps AES-256-CBC si `BACKUP_ENCRYPTION_KEY` defini ;
  procedure et exercice de restauration dans `docs/backups-restore.md`.
- **Qualite** : gate couverture backend >= 70 % en CI (mesure 78 %),
  E2E Playwright (register -> dashboard, login erreur) en job CI dedie.
