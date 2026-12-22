# Deploy JobBoot to Oracle Cloud Free Tier from Windows

## Prerequisites (on your Windows machine)
- **WSL2** (Windows Subsystem for Linux) — recommended for Docker
- **OR** Docker Desktop for Windows
- **Git for Windows** (includes SSH)
- **PowerShell 7+** (optional but recommended)

---

## Step 1: Oracle Cloud Setup (browser, any OS)

1. **Sign up** at https://cloud.oracle.com/free
   - Needs credit card for verification (no charge)
2. **Create VM Instance:**
   - Compute → Instances → Create Instance
   - Name: `jobboot-server`
   - Image: **Ubuntu 22.04** or **24.04**
   - Shape: **Ampere (ARM)** → 4 OCPUs, 24 GB RAM (Always Free)
   - Networking: Create new VCN → Assign public IPv4
   - **SSH Keys:** Paste your **public key** (see below)

### Generate SSH Key on Windows
```powershell
# In PowerShell
ssh-keygen -t ed25519 -C "jobboot-deploy"
# Press Enter for defaults, optional passphrase

# View public key (copy this to Oracle)
cat ~/.ssh/id_ed25519.pub
# OR
Get-Content ~/.ssh/id_ed25519.pub
```

---

## Step 2: Configure Oracle Firewall (Security Lists)

In Oracle Console → VCN → Security Lists → Default Security List → **Add Ingress Rules**:

| Source CIDR | Protocol | Port | Description |
|-------------|----------|------|-------------|
| 0.0.0.0/0   | TCP      | 22   | SSH         |
| 0.0.0.0/0   | TCP      | 80   | HTTP        |
| 0.0.0.0/0   | TCP      | 443  | HTTPS       |
| 0.0.0.0/0   | TCP      | 3000 | Frontend    |
| 0.0.0.0/0   | TCP      | 8000 | Backend API |

---

## Step 3: Connect & Provision Server (from Windows)

### Option A: PowerShell SSH (Windows 10/11 built-in)
```powershell
# Connect (replace YOUR_IP)
ssh ubuntu@YOUR_PUBLIC_IP

# Accept fingerprint on first connect: type "yes"
```

### Option B: Windows Terminal / Git Bash / WSL
```bash
ssh ubuntu@YOUR_PUBLIC_IP
```

---

## Step 4: On the Ubuntu Server (run these commands via SSH)

```bash
# 1. Update & install Docker
sudo apt update && sudo apt upgrade -y
sudo apt install -y docker.io docker-compose-plugin git ufw

# 2. Add user to docker group
sudo usermod -aG docker $USER
newgrp docker

# 3. Configure Ubuntu firewall
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 3000/tcp
sudo ufw allow 8000/tcp
sudo ufw enable

# 4. Clone repo
git clone https://github.com/Anis017/JobBoot-.git
cd JobBoot-/JobBoot-main

# 5. Copy environment files
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

---

## Step 5: Configure Environment (on server via SSH)

```bash
# Edit backend/.env with your values
nano backend/.env
```

**Minimum required changes in `backend/.env`:**
```env
JWT_SECRET=your-64-char-hex-secret          # Generate: openssl rand -hex 32
OWNER_EMAIL=your-email@example.com          # Your email for free unlimited access
OWNER_BOOTSTRAP_SECRET=your-32-char-secret  # Generate: openssl rand -hex 16
CORS_ORIGINS=http://YOUR_SERVER_IP,http://YOUR_SERVER_IP:3000
FRONTEND_URL=http://YOUR_SERVER_IP
TRUST_PROXY_HEADERS=true
```

```bash
# Edit frontend/.env.local for local non-Docker runs
nano frontend/.env.local
```
```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

For the Docker production build, Compose reads `NEXT_PUBLIC_API_URL` from the project root `.env` (not `frontend/.env.local`). Set it to the public origin **without** a path, e.g. `NEXT_PUBLIC_API_URL=https://app.example.com`; nginx routes `/api/` to the backend. If the API is on a separate host, use that origin and allow it in `CORS_ORIGINS`.

---

## Step 6: Launch Application

Production uses the override (Postgres, Redis, Celery workers/beat, nginx with HTTPS):

```bash
# Build and start all services
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Pre-flight:
- `nginx.conf` has your domain in `server_name` (or run `prepare-deploy.ps1`).
- `./certs/fullchain.pem` and `./certs/privkey.pem` exist.
- The project root `.env` contains `NEXT_PUBLIC_API_URL=https://yourdomain` (origin, no `/api`).
- `backend/.env` exists on the server with real secrets (never commit it).

For a first HTTP-only smoke test (no TLS yet), run the base stack:
```bash
docker compose up -d --build
curl http://localhost:8000/api/health
curl http://localhost:3000
```

Then check the production stack:
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f backend
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f nginx
```

Wait 2-3 minutes. Test:
```bash
curl https://yourdomain/api/health
curl https://yourdomain
```

---

## Step 7: Access from Windows Browser

Base/HTTP stack:
- Frontend: `http://YOUR_PUBLIC_IP:3000`
- API docs: `http://YOUR_PUBLIC_IP:8000/docs`

Production with HTTPS:
- App: `https://yourdomain.com`
- Health: `https://yourdomain.com/api/health`

(The production nginx only proxies `/api/` to the backend; `/docs` stays available on the direct backend port during the base/HTTP smoke test, not on the public HTTPS origin.)

---

## Step 8: (Optional) Custom Domain + HTTPS

### On server:
```bash
# 1. Point domain A record to YOUR_PUBLIC_IP

# 2. Stop the proxy so port 80 is free for certbot
cd /home/ubuntu/JobBoot-/JobBoot-main
docker compose -f docker-compose.yml -f docker-compose.prod.yml stop nginx

# 3. Get SSL certs
sudo apt install -y certbot
sudo certbot certonly --standalone -d yourdomain.com -d www.yourdomain.com

# 4. Copy certs
sudo mkdir -p /home/ubuntu/JobBoot-/JobBoot-main/certs
sudo cp /etc/letsencrypt/live/yourdomain.com/fullchain.pem /home/ubuntu/JobBoot-/JobBoot-main/certs/
sudo cp /etc/letsencrypt/live/yourdomain.com/privkey.pem /home/ubuntu/JobBoot-/JobBoot-main/certs/
sudo chown -R ubuntu:ubuntu /home/ubuntu/JobBoot-/JobBoot-main/certs

# 5. Ensure nginx.conf server_name matches the domain
#    (prepare-deploy.ps1 updates the placeholders; otherwise edit server_name)

# 6. Start with the production override (nginx.conf + certs are used here)
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# 7. Update backend/.env with HTTPS URLs
nano backend/.env
# CORS_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
# FRONTEND_URL=https://yourdomain.com
# TRUST_PROXY_HEADERS=true

# 8. Set NEXT_PUBLIC_API_URL in the project root .env (origin, no /api)
#    NEXT_PUBLIC_API_URL=https://yourdomain.com
```

---

## Step 9: Auto-Start on Boot (on server)

```bash
sudo tee /etc/systemd/system/jobboot.service > /dev/null <<'EOF'
[Unit]
Description=JobBoot SaaS
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/home/ubuntu/JobBoot-/JobBoot-main
ExecStart=/usr/bin/docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
ExecStop=/usr/bin/docker compose -f docker-compose.yml -f docker-compose.prod.yml down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable jobboot
sudo systemctl start jobboot
```

---

## Windows-Specific Tips

### File Editing on Server from Windows
```powershell
# Use VS Code Remote SSH (best experience)
# Install "Remote - SSH" extension in VS Code
# Connect to ubuntu@YOUR_IP → edit files graphically
```

### Or edit locally, sync via Git:
```powershell
# On Windows
git clone https://github.com/Anis017/JobBoot-.git
cd JobBoot-\JobBoot-main
# Edit files
# Never commit backend/.env, the root .env or frontend/.env.local (secrets).
git add nginx.conf docker-compose.prod.yml ORACLE_DEPLOY.md WINDOWS_DEPLOY.md prepare-deploy.ps1 .gitignore
git commit -m "config"
git push

# On server (SSH)
cd JobBoot-/JobBoot-main
git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

### Generate Secrets on Windows
Use the preparation script (secure RNG, writes `backend/.env` and the root `.env`, updates `nginx.conf`):
```powershell
.\prepare-deploy.ps1 -OwnerEmail your-email@example.com -Domain app.example.com
```
Do not commit `backend/.env` or the root `.env`; create them on the server instead. `Get-Random` is not cryptographically secure, so avoid it for production secrets.

---

## Troubleshooting from Windows

| Issue | Check |
|-------|-------|
| Can't SSH | Security List port 22, correct IP, SSH key |
| Site not loading | `docker compose ps`, `docker compose logs backend` |
| DB connection error | `docker compose logs db`, wait for healthcheck |
| Out of memory | Reduce Celery concurrency in docker-compose.yml |

---

## Cost: $0/month forever

| Resource | Oracle Free Tier |
|----------|------------------|
| ARM VM | 4 OCPUs, 24 GB RAM |
| Storage | 200 GB |
| Bandwidth | 10 TB/month |

Your full stack runs permanently free: PostgreSQL + Redis + FastAPI + Celery (3 workers) + Next.js frontend.