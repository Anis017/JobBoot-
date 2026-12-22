# Deploy JobBoot to Oracle Cloud Free Tier (Permanently Free)

## Prerequisites
- Oracle Cloud account (sign up at https://oracle.com/cloud/free - needs credit card for verification, no charge)
- GitHub repo with your code
- Domain name (optional, can use IP)

---

## Step 1: Create Oracle Cloud Account & VM

1. **Sign up** at https://cloud.oracle.com/free
2. **Create a VM instance:**
   - Compute → Instances → Create Instance
   - Name: `jobboot-server`
   - Image: **Ubuntu 22.04** (or 24.04)
   - Shape: **Ampere (ARM)** → 4 OCPUs, 24 GB RAM (Always Free)
   - OR **AMD** → 1 OCPU, 6 GB RAM (Always Free) — tighter but works
   - Networking: Create new VCN → Assign public IPv4
   - SSH keys: Paste your public key (`~/.ssh/id_ed25519.pub` or generate new)
   - Click **Create**

3. **Wait for "Running" state** (2-3 min), note the **Public IP**.

---

## Step 2: Configure Firewall (Security Lists)

In Oracle Console:
1. **VCN** → your VCN → **Security Lists** → Default Security List
2. **Add Ingress Rules** (stateless):
   | Source CIDR | Protocol | Port | Description |
   |-------------|----------|------|-------------|
   | 0.0.0.0/0   | TCP      | 22   | SSH         |
   | 0.0.0.0/0   | TCP      | 80   | HTTP        |
   | 0.0.0.0/0   | TCP      | 443  | HTTPS       |
   | 0.0.0.0/0   | TCP      | 3000 | Frontend (dev) |
   | 0.0.0.0/0   | TCP      | 8000 | Backend API |

3. **Also configure Ubuntu firewall** (after SSH):
   ```bash
   sudo ufw allow 22/tcp
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   sudo ufw allow 3000/tcp
   sudo ufw allow 8000/tcp
   sudo ufw enable
   ```

---

## Step 3: SSH & Install Docker

```bash
# SSH in (replace IP)
ssh ubuntu@YOUR_PUBLIC_IP

# Update & install Docker
sudo apt update && sudo apt upgrade -y
sudo apt install -y docker.io docker-compose-plugin git

# Add user to docker group
sudo usermod -aG docker $USER
newgrp docker  # or logout/login

# Verify
docker compose version
```

---

## Step 4: Clone & Configure Project

```bash
# Clone your repo
git clone https://github.com/Anis017/JobBoot-.git
cd JobBoot-/JobBoot-main

# Copy env files
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

---

## Step 5: Configure Environment Variables

Edit `backend/.env` with production values:

```bash
# Required - generate secure secrets (on the server)
JWT_SECRET=$(openssl rand -hex 32)
OWNER_BOOTSTRAP_SECRET=$(openssl rand -hex 16)

# Database (use local Postgres from docker-compose)
DATABASE_URL=postgresql://jobboot:jobboot@db:5432/jobboot
REDIS_URL=redis://redis:6379/0

# CORS & Frontend URL (same origin behind nginx, e.g. https://app.example.com)
FRONTEND_URL=https://app.example.com
CORS_ORIGINS=https://app.example.com,https://www.app.example.com
TRUST_PROXY_HEADERS=true

# Owner account (gets unlimited free access)
OWNER_EMAIL=your-email@example.com

# AI (optional - template mode works without keys)
# GEMINI_API_KEY=
# OPENAI_API_KEY=

# Stripe (optional - test mode works without keys)
# STRIPE_SECRET_KEY=
# STRIPE_WEBHOOK_SECRET=
# STRIPE_PRICE_PRO=
# STRIPE_PRICE_TURBO=

# Email (optional - configure for production)
# SMTP_HOST=
# SMTP_PORT=
# SMTP_USER=
# SMTP_PASSWORD=
# SMTP_FROM=

# File storage (local for now)
UPLOAD_DIR=/app/backend/uploads
```

Edit `frontend/.env.local` for local non-Docker runs only:
```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
```

For the Docker production build, Compose reads `NEXT_PUBLIC_API_URL` from the project root `.env` (not `frontend/.env.local`). Set it to the public origin **without** a path, e.g. `NEXT_PUBLIC_API_URL=https://app.example.com`; nginx routes `/api/` to the backend. If the API is on a separate host, use that origin instead and allow it in `CORS_ORIGINS`.

---

## Step 6: Launch with Docker Compose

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

Wait 2-3 minutes for everything to start. Test:
```bash
curl https://yourdomain/api/health
curl https://yourdomain
```

---

## Step 7: Set Up Reverse Proxy (Nginx + SSL)

### Option A: Quick HTTP only (for testing)
```bash
# Nginx already in docker-compose, just ensure nginx.conf points to correct upstream
# Access: http://YOUR_PUBLIC_IP
```

### Option B: Production with HTTPS (recommended)
1. **Point domain** to your IP (A record, and www if used).
2. **Stop the proxy** so port 80 is free for certbot:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml stop nginx
   # or, if only the base stack is running: docker compose stop nginx
   ```
3. **Get SSL certs** (Let's Encrypt):
   ```bash
   # Install certbot
   sudo apt install -y certbot

   # Get cert (replace domain)
   sudo certbot certonly --standalone -d yourdomain.com -d www.yourdomain.com
   ```
4. **Copy certs** to project:
   ```bash
   sudo mkdir -p ./certs
   sudo cp /etc/letsencrypt/live/yourdomain.com/fullchain.pem ./certs/
   sudo cp /etc/letsencrypt/live/yourdomain.com/privkey.pem ./certs/
   sudo chown -R $USER:$USER ./certs
   ```
5. **Ensure nginx.conf server_name** matches the domain (the production file already contains the HTTPS server block; `prepare-deploy.ps1` updates it).
6. **Start the stack with the production override:**
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
   ```

---

## Step 8: Auto-Start on Boot

```bash
# Create systemd service
sudo tee /etc/systemd/system/jobboot.service > /dev/null <<EOF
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

## Step 9: Set Up Automated Backups (Optional)

```bash
# Create backup script
cat > /home/ubuntu/backup.sh <<'EOF'
#!/bin/bash
cd /home/ubuntu/JobBoot-/JobBoot-main
docker compose exec -T db pg_dump -U jobboot jobboot | gzip > /home/ubuntu/backups/jobboot_$(date +%F_%H%M%S).sql.gz
# Keep last 7 days
find /home/ubuntu/backups -name "jobboot_*.sql.gz" -mtime +7 -delete
EOF

chmod +x /home/ubuntu/backup.sh
mkdir -p /home/ubuntu/backups

# Add to crontab (daily at 3 AM)
(crontab -l 2>/dev/null; echo "0 3 * * * /home/ubuntu/backup.sh") | crontab -
```

---

## Step 10: Monitor & Maintain

```bash
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

# Check logs
$COMPOSE logs -f --tail=100 backend

# Restart a service
$COMPOSE restart backend

# Update code
cd /home/ubuntu/JobBoot-/JobBoot-main
git pull
$COMPOSE up -d --build

# Check disk space
df -h
docker system df
```

---

## Costs: **$0/month forever**

| Resource | Oracle Free Tier |
|----------|------------------|
| ARM VM | 4 OCPUs, 24 GB RAM |
| AMD VM | 1 OCPU, 6 GB RAM |
| Storage | 200 GB block volume |
| Bandwidth | 10 TB/month |
| Load Balancer | 1 free (if needed) |

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Services won't start | `docker compose logs <service>` |
| Out of memory | Use AMD shape, reduce Celery concurrency |
| Port not accessible | Check Oracle Security Lists + `ufw` |
| DB connection failed | Ensure `db` service is healthy first |
| SSL cert errors | Verify domain points to IP, renew with `certbot renew` |

---

## Next Steps

1. **Custom domain** → Point A record to your IP
2. **Email** → Add SendGrid/Mailgun SMTP to `.env`
3. **Stripe** → Add keys for Pro/Turbo plans
4. **AI** → Add Gemini/OpenAI keys for better generation
5. **Monitoring** → Add UptimeRobot (free) for health checks

Your SaaS is now running permanently free on Oracle Cloud! 🚀