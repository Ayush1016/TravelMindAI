# TravelMind AI — Minimal AWS Production Deployment Guide (`ap-south-1`)

## 1. Architecture Overview

This setup deploys TravelMind AI on AWS with zero Redis, zero Celery, zero NAT Gateway, zero Load Balancer (ALB), and zero managed RDS overhead:

- **Amazon S3 (Private):** Hosts compiled React static files (`frontend/dist/`). All public access is blocked.
- **Amazon CloudFront:** Provides global HTTPS CDN with **Origin Access Control (OAC)** for S3 (`/*`) and routes API/health requests (`/api/*`, `/health`, `/ready`) to the EC2 backend over a single HTTPS origin (preventing browser mixed-content issues and eliminating ALB cost).
- **Amazon ECR (Private):** Stores the FastAPI backend Docker image in `ap-south-1`.
- **Amazon EC2 (`ap-south-1`):** Runs `travelmind-backend` (FastAPI + LangGraph + MCP) and `travelmind-postgres` (`postgres:16-alpine`) via `docker-compose.prod.yml` with a persistent EBS `postgres_data` volume.
- **IAM Instance Role & AWS SSM Session Manager:** Allows EC2 to pull images from ECR and grants secure shell access without opening SSH port `22` or storing AWS access keys on EC2.

---

## 2. Backend ECR Image Build & Push (`ap-south-1`)

Match the Docker build platform to your EC2 CPU architecture:
- **`t3.micro` / `t3.small` (`x86_64`):** `linux/amd64`
- **`t4g.micro` / `t4g.small` (`arm64`):** `linux/arm64` (using `docker buildx`)

```powershell
# 1. Create private ECR repository once
aws ecr create-repository --repository-name travelmind-backend --region ap-south-1

# 2. Authenticate Docker to ECR
aws ecr get-login-password --region ap-south-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com

# 3. Build and push (example for linux/amd64 on t3.micro/t3.small)
docker build --platform linux/amd64 -t <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/travelmind-backend:v1 ./backend
docker push <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/travelmind-backend:v1
```

*Tip:* Add an ECR lifecycle policy keeping only the last 3–5 tagged images so private ECR storage stays near `$0.05–$0.10/month`.

---

## 3. IAM Instance Role & EC2 Setup (`ap-south-1`)

1. **Create EC2 IAM Role (`TravelMindEC2Role`):**
   Attach AWS managed policies:
   - `AmazonSSMManagedInstanceCore` (enables SSM Session Manager without SSH port 22)
   - `AmazonEC2ContainerRegistryReadOnly` (allows `docker pull` from private ECR)
2. **Launch EC2 Instance (`ap-south-1`):**
   - **AMI:** Amazon Linux 2023 or Ubuntu 24.04 LTS (matching `x86_64` or `arm64`).
   - **Instance Type:** `t3.small` (2 GiB RAM, `~$16.35/mo`), `t4g.small` (`arm64`, 2 GiB RAM, `~$8.18/mo`), or `t3.micro` (1 GiB RAM, `~$8.18/mo` — add 1–2 GB swap file if running 1 GiB RAM).
   - **Storage:** `20 GB gp3` EBS (`~$1.82/mo`).
   - **IAM Instance Profile:** Attach `TravelMindEC2Role`.
   - **Key Pair:** Not required when using SSM.
   - **Security Group (`travelmind-ec2-sg`):**
     - **Single-Origin Loopback + Cloudflare Tunnel (Zero Inbound Ports, Recommended without Custom Domain):** Leave Security Group inbound rules empty (`Ingress: []`), keep `BACKEND_BIND_HOST=127.0.0.1`, run loopback `travelmind-nginx` (`127.0.0.1:8080`), and connect outbound via `cloudflared` (Section 10).
     - **CloudFront Direct Origin (Alternative):** Allow TCP `8000` only from `com.amazonaws.global.cloudfront.origin-facing`, set `BACKEND_BIND_HOST=0.0.0.0`, and enforce `ORIGIN_VERIFY_SECRET` (`X-Origin-Verify` header).
     - Never open port `5432`, `22`, or Docker daemon ports publicly.
     - **Outbound:** Allow HTTPS (`443`) for OpenRouter, Open-Meteo, Overpass, Duffel, Google Maps, ECR pulls, and optional SMTP (`587`).
3. **Connect via SSM & Install Docker:**
   ```bash
   aws ssm start-session --target <INSTANCE_ID> --region ap-south-1
   ```
   Install `docker` and the `docker compose` plugin, add a 2 GB swap file on 1 GiB instances, and verify `docker compose version`.

---

## 4. EC2 Environment & Docker Compose Deployment

Copy `docker-compose.prod.yml` onto EC2 (e.g., `/opt/travelmind/docker-compose.prod.yml`) and create `/opt/travelmind/.env` (`chmod 600 .env`) with strong, unique secrets:

```env
ENVIRONMENT=production
ECR_BACKEND_IMAGE=<ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/travelmind-backend:v1

POSTGRES_USER=tm_prod_app
POSTGRES_PASSWORD=<STRONG_16_PLUS_CHAR_PASSWORD>
POSTGRES_DB=travelmind

JWT_SECRET_KEY=<64_CHAR_HEX_FROM_secrets_token_hex_32>
CORS_ORIGINS=https://<DISTRIBUTION_DOMAIN>.cloudfront.net
APP_BASE_URL=https://<DISTRIBUTION_DOMAIN>.cloudfront.net
ORIGIN_VERIFY_SECRET=<64_CHAR_HEX_FOR_X_ORIGIN_VERIFY_HEADER>
BACKEND_BIND_HOST=127.0.0.1

OPENROUTER_API_KEY=<OPTIONAL>
DUFFEL_API_TOKEN=<OPTIONAL>
GOOGLE_MAPS_API_KEY=<OPTIONAL>
SMTP_HOST=
```

Start PostgreSQL and Backend on EC2:

```bash
cd /opt/travelmind
aws ecr get-login-password --region ap-south-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

Verify startup migrations (`004_fk_and_indexes`) and readiness:

```bash
docker compose -f docker-compose.prod.yml exec backend alembic current
docker compose -f docker-compose.prod.yml exec backend curl -fsS http://127.0.0.1:8000/health
docker compose -f docker-compose.prod.yml exec backend curl -fsS http://127.0.0.1:8000/ready
```

---

## 5. S3 Frontend Deployment & CloudFront OAC Setup

1. **Create Private S3 Bucket (`ap-south-1`):**
   - Enable **Block All Public Access** (`ON`).
   - Do **not** enable S3 Static Website Hosting (OAC uses the S3 REST endpoint directly).
2. **Build & Upload Frontend (`VITE_API_BASE_URL` empty for CloudFront `/api/*` proxy):**
   ```powershell
   cd d:\TravelMindAI\frontend
   $env:VITE_API_BASE_URL = ""
   $env:VITE_GOOGLE_MAPS_API_KEY = "<OPTIONAL_BROWSER_RESTRICTED_KEY>"
   npm ci
   npm run build
   aws s3 sync dist/ s3://<FRONTEND_BUCKET_NAME>/ --delete --region ap-south-1
   ```
3. **Create CloudFront Distribution:**
   - **Origin 1 (Frontend S3):** Select `<FRONTEND_BUCKET>.s3.ap-south-1.amazonaws.com`, create & attach **Origin Access Control (OAC)**, and apply the generated S3 bucket policy granting `s3:GetObject` only to that CloudFront distribution ARN.
   - **Origin 2 (EC2 Backend API):**
     - EC2 Public DNS (`ec2-....ap-south-1.compute.amazonaws.com`), port `8000`, `Protocol: HTTP only` (CloudFront viewer stays HTTPS), with Custom Origin Header `X-Origin-Verify: <ORIGIN_VERIFY_SECRET>` (or HTTPS `443` if terminating TLS with a custom domain).
   - **Default Cache Behavior (`*` → Origin 1 S3):** `Redirect HTTP to HTTPS`, `CachingOptimized`, `GET/HEAD`.
   - **API Cache Behaviors (`Origin 2 EC2`):** Create behaviors for `/api/*`, `/health`, and `/ready`:
     - Allowed HTTP Methods: `GET, HEAD, OPTIONS, PUT, POST, PATCH, DELETE`
     - Viewer Protocol Policy: `Redirect HTTP to HTTPS`
     - Cache Policy: `CachingDisabled`
     - Origin Request Policy: `AllViewerExceptHostHeader` (forwards `Authorization` JWT header, query strings, and cookies).
   - **SPA Routing (CloudFront Function — Do NOT use distribution-wide 403/404 Custom Error Pages):**
     Attach [`../infra/cloudfront/spa-rewrite.js`](../infra/cloudfront/spa-rewrite.js) as a `viewer-request` CloudFront Function **only** on the `Default (*)` S3 behavior so React SPA routes rewrite to `/index.html` without altering API `403`/`404` JSON responses.
4. **Update EC2 `.env`:** Set `CORS_ORIGINS` and `APP_BASE_URL` to `https://<DISTRIBUTION_DOMAIN>.cloudfront.net`, then restart `backend`:
   ```bash
   docker compose -f docker-compose.prod.yml up -d backend
   ```
5. **Invalidate CloudFront Cache on Frontend Updates:**
   ```powershell
   aws cloudfront create-invalidation --distribution-id <DIST_ID> --paths "/index.html"
   ```

---

## 6. Database Migration, Backup & Restoration

- **Automated Daily Backups (`scripts/backup_postgres.sh` + systemd timer):**
  Install [`../scripts/backup_postgres.sh`](../scripts/backup_postgres.sh), [`../infra/systemd/travelmind-pg-backup.service`](../infra/systemd/travelmind-pg-backup.service), and [`../infra/systemd/travelmind-pg-backup.timer`](../infra/systemd/travelmind-pg-backup.timer) on EC2 (`chmod +x /opt/travelmind/scripts/backup_postgres.sh`), copy unit files to `/etc/systemd/system/`, and run `systemctl enable --now travelmind-pg-backup.timer`. Backups use `pg_dump -F c`, verify `pg_restore --list`, retain 7 days locally, and upload to `s3://${BACKUP_S3_BUCKET}/${BACKUP_S3_PREFIX}` (`--sse AES256`) using the EC2 IAM Role.
- **Pre-Migration Check (when upgrading an existing PostgreSQL database):**
  ```bash
  docker compose -f docker-compose.prod.yml exec postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -F c -f /tmp/pre_migration_backup.dump
  docker compose -f docker-compose.prod.yml exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT gm.id, gm.trip_id, gm.user_id FROM group_members gm LEFT JOIN users u ON gm.user_id = u.id WHERE gm.user_id IS NOT NULL AND u.id IS NULL;"
  ```
- **Manual / Verified Migration:**
  ```bash
  docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
  ```
- **Restore from Backup (`pg_restore`):**
  ```bash
  docker compose -f docker-compose.prod.yml exec -T postgres pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists < /opt/travelmind/backups/travelmind_latest.dump
  ```
- **Optional SQLite → PostgreSQL Import (`scripts.migrate_sqlite_to_postgres`):**
  Run from EC2 after copying `travelmind.db` securely via SSM/S3 and backing it up:
  ```bash
  TARGET_DATABASE_URL="postgresql+psycopg://<USER>:<PASS>@<HOST>:5432/<DB>" python -m scripts.migrate_sqlite_to_postgres
  ```

---

## 7. Rollback Procedure

1. **Application Rollback:** Point `ECR_BACKEND_IMAGE` in `.env` to the previous verified image tag (e.g., `:v1`) and run `docker compose -f docker-compose.prod.yml up -d backend`.
2. **Schema Rollback (`004_fk_and_indexes` → `003_real_places_fields`):**
   ```bash
   docker compose -f docker-compose.prod.yml exec backend alembic downgrade 003_real_places_fields
   ```
3. **Full Data Rollback:** Stop `backend`, restore the pre-migration dump via `pg_restore`, then restart `backend`.

---

## 8. Cost-Control Recommendations (`$100` Free Plan Credits)

- Estimated burn (`ap-south-1`): **`~$13.75/mo`** (`t3.micro` or `t4g.small` + `20 GB gp3` + `1 Public IPv4` + minimal S3/ECR; CloudFront stays `$0` under Always Free `1 TB/mo` + `10M req/mo`).
- Set an **AWS Budgets** cost alert at `$15/mo` and `$50/mo` (also earns a `$20` Free Tier onboarding credit).
- Keep CloudWatch logging within the **Always Free `5 GB/mo`** cap (`docker-compose.prod.yml` already caps local JSON logs at `10m x 3`).
- Avoid adding managed RDS (`+$18–$22/mo`), ALB (`+$16+/mo`), or NAT Gateway (`+$32+/mo`) unless scaling beyond a single EC2 host.

---

## 9. GitHub Actions CI/CD (OIDC, No Static AWS Keys)

Workflows in `.github/workflows/` (`deploy-frontend.yml`, `deploy-backend.yml`, `rollback-backend.yml`) use `aws-actions/configure-aws-credentials@v4` with GitHub OIDC (`id-token: write`):
- **GitHub Secret:** `AWS_GITHUB_DEPLOY_ROLE_ARN` (IAM role trusting `token.actions.githubusercontent.com` for your repository/branch, scoped to S3 sync, CloudFront invalidation, ECR push, and `ssm:SendCommand` on the target EC2 instance).
- **GitHub Variables:** `FRONTEND_S3_BUCKET`, `CLOUDFRONT_DISTRIBUTION_ID`, `ECR_REPOSITORY`, `EC2_INSTANCE_ID`, `DOCKER_PLATFORM` (`linux/arm64` for `t4g`, `linux/amd64` for `t3`), and optional `VITE_GOOGLE_MAPS_API_KEY`.

---

## 10. Alternative Public HTTPS Delivery: Single-Origin Nginx + Cloudflare Quick Tunnel (Zero Inbound Ports)

When AWS CloudFront distribution creation is unavailable on a newly opened AWS account, serve both the React production bundle and FastAPI API from one loopback origin on EC2 (`127.0.0.1:8080`) and expose it over HTTPS via an outbound-only **Cloudflare Quick Tunnel** (`trycloudflare.com`):

1. **Scoped Frontend S3 Read on `TravelMindEC2Role`:** Grant only `s3:ListBucket` on `arn:aws:s3:::<FRONTEND_BUCKET>` and `s3:GetObject` on `arn:aws:s3:::<FRONTEND_BUCKET>/*`, then sync compiled assets onto EC2:
   ```bash
   aws s3 sync s3://<FRONTEND_BUCKET>/ /opt/travelmind/frontend_dist/ --delete
   ```
2. **Loopback Nginx Reverse Proxy (`docker-compose.prod.yml` + `nginx/nginx.prod.conf.template`):**
   - Binds exclusively to `127.0.0.1:8080` (`BACKEND_BIND_HOST=127.0.0.1` keeps FastAPI on `127.0.0.1:8000` + internal Docker bridge; PostgreSQL stays internal-only on `5432`).
   - Serves `/opt/travelmind/frontend_dist` with SPA fallback (`try_files $uri $uri/ /index.html;`), `gzip` compression, `server_tokens off`, `/api/auth/` rate limiting (`20r/m`, `burst=15`), and dynamic Docker DNS resolution (`resolver 127.0.0.11 valid=10s`) while proxying `/api/`, `= /health`, and `= /ready` to `http://backend:8000` with `Cache-Control: no-store` and injecting `X-Origin-Verify` from `ORIGIN_VERIFY_SECRET`.
   - Zero inbound Security Group rules (`Ingress: []`) are required on EC2.
3. **Systemd Quick Tunnel with Automatic Origin Self-Healing (`infra/systemd/travelmind-tunnel.service` + `scripts/sync_tunnel_origin.sh`):**
   - Install `cloudflared` (`aarch64` RPM on `t4g.small`), copy [`../infra/systemd/travelmind-tunnel.service`](../infra/systemd/travelmind-tunnel.service) to `/etc/systemd/system/`, and enable `systemctl enable --now travelmind-tunnel.service`.
   - `ExecStartPost=+/opt/travelmind/scripts/sync_tunnel_origin.sh --post-start` automatically polls `journalctl` for up to 30 seconds whenever `travelmind-tunnel.service` starts or EC2 reboots, updates `CORS_ORIGINS` and `APP_BASE_URL` in `/opt/travelmind/.env` if the `https://*.trycloudflare.com` hostname rotated, and recreates `travelmind-backend` only when changed.
4. **Resolving the AWS CloudFront Account Verification Hold (Optional Transition to CloudFront OAC):**
   - New AWS Free Plan accounts frequently encounter `AccessDenied: Your account must be verified before you can add new CloudFront resources` on `cloudfront:CreateDistribution`. This hold cannot be cleared via IAM or Service Quotas.
   - To lift it at `$0` cost (no paid AWS Support plan required), open **AWS Support Center → Create case → Account and billing** (`Service: Account`, `Category: Activation / Verification`), paste the `CreateDistribution` `AccessDenied` message, and request CloudFront distribution enablement. Once approved by AWS Support, follow Section 5 using the already-created OAC and `travelmind-spa-rewrite` CloudFront Function.
