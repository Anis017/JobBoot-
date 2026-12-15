# JobBoot SaaS

**Plateforme SaaS bilingue (FR/EN) de veille emploi, scoring intelligent, génération de candidatures IA (Gemini 4 / OpenAI) et auto-remplissage navigateur via Extension Chrome MV3.**

Inclut un mode **Fondateur gratuit illimité (`OWNER_EMAIL`)** pendant que les utilisateurs externes passent par les plans **Free / Pro / Turbo** (Stripe Subscriptions).

---

## Architecture du projet

```
JobBoot-main/
|-- job_scraper/          # Moteur de scraping multi-sources + CV parser + scoring + déduplication
|-- backend/              # API FastAPI multi-tenant, SQLAlchemy (SQLite / PostgreSQL), Auth JWT, Stripe, IA, Email SMTP
|-- frontend/             # Application web Next.js 15 + Tailwind CSS (FR/EN, Landing, Pricing, Dashboard, Admin)
|-- extension/            # Extension Chrome MV3 (Autofill Lever, Greenhouse, Ashby, WTTJ, LinkedIn + Tracker)
|-- tests/                # Suite de tests pytest (moteur + API SaaS + billing + extension)
|-- docker-compose.yml    # Déploiement backend + frontend
|-- start_dev.ps1         # Lancement local rapide (Windows)
```

---

## Démarrage rapide (Local Dev)

### 1. Configurer le Backend (`backend/.env`)

```powershell
Copy-Item backend\.env.example backend\.env
```

Dans `backend\.env`, définissez notamment :
- `OWNER_EMAIL=votre-email@exemple.com` → ce compte reçoit automatiquement le statut **Fondateur (`is_owner=True`, `plan="owner"`, gratuit & illimité)**.
- `GEMINI_API_KEY=...` (optionnel en local : sans clé, le mode `template` génère déjà des lettres et réponses ATS structurées FR/EN).
- `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_PRO`, `STRIPE_PRICE_TURBO` (en dev sans clés Stripe, un mode simulation test-checkout permet de tester les upgrades Pro/Turbo).

### 2. Lancer le Backend & Frontend

```powershell
# Terminal 1 : Backend FastAPI (:8000)
cd backend
..\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# Terminal 2 : Frontend Next.js (:3000)
cd frontend
npm run dev
```

Ou via PowerShell : `.\start_dev.ps1`

### 3. Installer l'Extension Chrome Auto-Apply

1. Ouvrez `chrome://extensions/` dans Chrome / Edge.
2. Activez **Mode développeur** (*Developer mode*).
3. Cliquez sur **Charger l'extension non empaquetée** (*Load unpacked*) et sélectionnez le dossier `extension/`.
4. Dans le Dashboard (`Abonnement & Extension`), copiez votre **Clé API Extension** (`jb_ext_...`) et collez-la dans le popup de l'extension.
5. Ouvrez une offre sur Lever, Greenhouse, Ashby, Welcome to the Jungle ou LinkedIn Easy Apply et cliquez sur **Autofill Form** (l'extension ne contourne pas les CAPTCHAs et vous laisse vérifier avant l'envoi).

---

## Mode CLI d'origine (toujours disponible)

Le pipeline CLI original continue de fonctionner :

```bash
cd job_scraper
python main.py
```

---

## Tests

```powershell
.\.venv\Scripts\pytest.exe tests -v
```
