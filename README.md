# Multi-Tenant AI Chatbot Backend – Data Ingestion Service

A production-grade, secure, tenant-isolated data ingestion backend for a multi-tenant AI chatbot SaaS platform. This service ingests, validates, parses, and persists documents (PDF, DOCX, TXT, Markdown) and crawls websites locally using Crawl4AI, storing raw and extracted artifacts in structured tenant directories while recording metadata in Neon PostgreSQL.

---

## Architecture Overview

```
                      +-----------------------------+
                      |   Client (Web App / API)    |
                      +--------------+--------------+
                                     |  HTTP (Bearer JWT)
                                     v
                      +-----------------------------+
                      |   FastAPI Application       |
                      |  - JWT Auth & Membership    |
                      |  - SSRF URL Validation      |
                      |  - File Upload & Validation |
                      |  - Atomic DB Transactions   |
                      +-------+-------------+-------+
                              |             |
           Write Metadata     |             | Atomic Save Original File
                              v             v
             +-------------------+       +-----------------------+
             | Neon PostgreSQL   |       | Local File Storage    |
             | - Users & Tenants |       | storage/tenants/      |
             | - Knowledge Bases |       |   {tenant_id}/        |
             | - Data Sources    |       |     sources/{src_id}/ |
             | - Source Pages    |       +-----------+-----------+
             | - Ingestion Jobs  |                   ^
             +---------+---------+                   | Read / Write
                       ^                             | Extracted Text
                       | Atomic Claim (SKIP LOCKED)  | & Crawled Pages
                       v                             |
             +-------------------+                   |
             | Ingestion Worker  +-------------------+
             | - Document Parser |
             | - Crawl4AI Engine |
             | - Retries & Lease |
             +-------------------+
```

---

## Directory Structure

```
business-chatbot/
│
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI application factory & router mounting
│   ├── config.py                   # Pydantic Settings configuration & validation
│   ├── database.py                 # SQLAlchemy engine, sessionmaker & Base
│   ├── dependencies.py             # Auth, DB, and tenant-scoped FastAPI dependencies
│   │
│   ├── models/                     # SQLAlchemy 2.x Declarative Models
│   │   ├── __init__.py
│   │   ├── user.py                 # User credentials & timestamps (Argon2id)
│   │   ├── tenant.py               # Tenant (business entity) records
│   │   ├── tenant_membership.py    # RBAC link between Users and Tenants
│   │   ├── knowledge_base.py       # Knowledge bases scoped by tenant
│   │   ├── data_source.py          # Data source metadata (website / document)
│   │   ├── source_page.py          # Web pages scraped per source
│   │   └── ingestion_job.py        # Background jobs with lease & retry tracking
│   │
│   ├── schemas/                    # Pydantic Request & Response Schemas
│   │   ├── __init__.py
│   │   ├── website.py              # Website submission schemas
│   │   ├── document.py             # Document upload response schemas
│   │   ├── knowledge_base.py       # Knowledge base CRUD schemas
│   │   ├── source.py               # Safe source metadata schemas (no internal paths)
│   │   └── ingestion.py            # Job status and auth schemas
│   │
│   ├── routes/                     # FastAPI Route Controllers (/api/v1)
│   │   ├── __init__.py
│   │   ├── health.py               # /health and /health/ready endpoints
│   │   ├── auth.py                 # /auth/register, /auth/login, /auth/tenants
│   │   ├── knowledge_bases.py      # /knowledge-bases CRUD
│   │   ├── websites.py             # /knowledge-bases/{kb_id}/websites
│   │   ├── documents.py            # /knowledge-bases/{kb_id}/documents
│   │   ├── sources.py              # /sources list, detail, and controlled deletion
│   │   └── ingestion_jobs.py       # /ingestion-jobs/{job_id} status
│   │
│   ├── services/                   # Business Logic & Infrastructure
│   │   ├── __init__.py
│   │   ├── website_scraper.py      # Crawl4AI local scraper wrapper
│   │   ├── document_parser.py      # PyMuPDF, python-docx, text/markdown parser
│   │   ├── local_storage.py        # Path-traversal-safe tenant filesystem management
│   │   ├── source_service.py       # Source queries & cascading lifecycle
│   │   ├── job_service.py          # Atomic PostgreSQL queue (SKIP LOCKED) & leases
│   │   └── ingestion_service.py    # Document & website job orchestration
│   │
│   ├── workers/                    # Background Workers
│   │   ├── __init__.py
│   │   ├── ingestion_worker.py     # Single-iteration job execution & error catcher
│   │   └── worker_runner.py        # Long-running daemon loop with graceful shutdown
│   │
│   └── security/                   # Security & Authorization
│       ├── __init__.py
│       ├── authentication.py       # Argon2id password hashing & JWT generation
│       ├── authorization.py        # Tenant membership & KB ownership verification
│       └── url_validation.py       # Defense-in-depth SSRF & private IP blocker
│
├── storage/
│   └── tenants/                    # Local storage root for tenant files
│       └── .gitkeep
│
├── tests/                          # Automated Unit & Integration Tests (94 passing)
│   ├── conftest.py                 # Test database (SQLite/PostgreSQL) & tenant fixtures
│   ├── test_health.py              # Health check tests
│   ├── test_knowledge_bases.py     # KB CRUD tests
│   ├── test_website_ingestion.py   # Website submission & validation tests
│   ├── test_document_upload.py     # Multipart document upload tests
│   ├── test_document_parser.py     # PyMuPDF, docx, markdown extraction tests
│   ├── test_local_storage.py       # Filesystem security & path-traversal tests
│   ├── test_ingestion_jobs.py      # Job status tests
│   ├── test_source_management.py   # Source listing, pagination & deletion tests
│   ├── test_tenant_isolation.py    # Cross-tenant boundary verification tests
│   ├── test_url_security.py        # Comprehensive SSRF & forbidden network tests
│   └── test_worker_recovery.py     # Worker crash recovery, leases & retry backoff tests
│
├── migrations/                     # Alembic database migrations
│   ├── env.py
│   └── versions/
│       └── 0001_initial_schema.py  # Initial table, constraint & index definitions
│
├── .env.example                    # Environment variable template
├── .gitignore                      # Git exclusion rules
├── requirements.txt                # Production Python dependencies
├── pyproject.toml                  # Project metadata & pytest configuration
├── Dockerfile                      # Production container image
├── .dockerignore                   # Docker build exclusions
└── README.md                       # Comprehensive system documentation
```

---

## Technology Stack

- **Language:** Python 3.11+
- **Web Framework:** FastAPI with Uvicorn
- **Database:** Neon PostgreSQL (using SQLAlchemy 2.0 and Psycopg 3)
- **Migrations:** Alembic
- **Document Processing:** PyMuPDF (`fitz`), `python-docx`, `chardet`
- **Web Crawling:** Crawl4AI (local execution via Playwright Chromium)
- **Authentication:** JWT (JSON Web Tokens) with Argon2id password hashing
- **Queue/Worker:** PostgreSQL-backed atomic job claiming (`FOR UPDATE SKIP LOCKED`) with lease-based crash recovery

---

## Local Storage Layout

Files are kept strictly separated by tenant UUID on persistent storage:

```
storage/tenants/
└── {tenant_uuid}/
    └── sources/
        └── {source_uuid}/
            ├── original/
            │   └── original.{ext}      # Uploaded document (PDF, DOCX, TXT, MD)
            ├── extracted/
            │   ├── content.txt         # Clean extracted text for downstream RAG
            │   └── metadata.json       # Document metrics & content hashes
            └── pages/
                ├── {page_uuid}.md      # Crawled webpage Markdown
                └── {page_uuid}.json    # Crawled webpage metadata
```

- Internal server paths are **never** returned in API responses.
- Paths are validated using `Path.resolve().relative_to(tenant_root)` to prevent any path traversal attacks.

---

## SSRF and URL Security Protections

Before any URL is ingested or crawled, `app/security/url_validation.py` enforces:
1. **Scheme Validation:** Only `http://` and `https://` are permitted (`file://`, `ftp://`, `gopher://`, `javascript:` are rejected).
2. **Localhost & Loopback:** Blocks `localhost`, `127.0.0.0/8`, `::1`, and `0.0.0.0`.
3. **Private IP Ranges:** RFC 1918 subnets (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) and carrier-grade NAT (`100.64.0.0/10`) are strictly blocked.
4. **Cloud Metadata Endpoints:** Explicitly blocks AWS/GCP/Azure/Oracle metadata IPs (`169.254.169.254`, `metadata.google.internal`, `169.254.170.2`, `100.100.100.200`).
5. **Dangerous Ports:** Blocks internal ports (SSH 22, Telnet 23, SMTP 25, MySQL 3306, PostgreSQL 5432, Redis 6379, MongoDB 27017, InfluxDB 8086).
6. **DNS Resolution Check:** Resolves domains and verifies the destination IP does not resolve to private/internal networks (preventing DNS rebinding).
7. **Redirect Protection:** Every redirect hop is re-validated through `validate_redirect_url()`.

---

## Setup & Installation

### 1. Prerequisites
- Python 3.11+
- Virtual environment tool (`venv`)
- PostgreSQL database (or Neon connection string)

### 2. Virtual Environment Setup
```bash
# Clone the repository and enter directory
cd business-chatbot

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Crawl4AI Browser Setup
Crawl4AI runs headless Chromium locally:
```bash
playwright install --with-deps chromium
# or:
python -m crawl4ai.setup
```

### 4. Configuration & Security

Copy `.env.example` to `.env` and configure your credentials:
```bash
cp .env.example .env
```

> **Security Note:** `.env` is ignored by Git in `.gitignore` (`.env` and `.env.*`). Never commit `.env` or credentials to version control. Always keep `.env.example` free of real secrets.

Configure the following variables in `.env`:
```env
APP_NAME=Business Chatbot Backend
APP_ENV=development
SECRET_KEY=change-me-to-a-secure-random-secret-key-at-least-32-chars
# Neon PostgreSQL connection string (supports standard postgresql:// or postgresql+psycopg://)
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/neondb?sslmode=require
STORAGE_ROOT=./storage/tenants
MAX_UPLOAD_SIZE_MB=20
MAX_WEBSITE_PAGES=100
MAX_CRAWL_DEPTH=3
PAGE_TIMEOUT_SECONDS=30
MAX_CRAWL_DURATION_SECONDS=900
MAX_CONCURRENT_CRAWLS=2
JOB_MAX_ATTEMPTS=3
JOB_RETRY_BASE_SECONDS=5
JOB_LEASE_SECONDS=300
ALLOWED_CORS_ORIGINS=["http://localhost:3000"]
```

### 5. Verify Database Connectivity

Verify that the application can connect to your Neon PostgreSQL instance:
```bash
python -c "from app.database import check_db_connection; print('Connected:', check_db_connection())"
```

### 6. Run Database Migrations

Alembic is the single source of truth for all schema modifications.

```bash
# View migration history
alembic history

# Inspect the current revision before upgrading
alembic current

# Apply all migrations to head (creates all 7 tables and enums)
alembic upgrade head

# Confirm the current revision after upgrading
alembic current
```

#### Generating Future Migrations
When adding or altering SQLAlchemy models in `app/models/`:
```bash
alembic revision --autogenerate -m "add_new_feature_table"
alembic upgrade head
```

### 7. Seed Development Sample Data

To populate the database with a consistent development dataset (3 users, 3 tenants, 3 memberships, 3 knowledge bases, and 3 data sources):

```bash
python -m app.scripts.seed_demo_data
```

The seed script is **idempotent** and safe to run multiple times:
- Users: `demo.owner@example.com`, `demo.admin@example.com`, `demo.member@example.com` (passwords hashed using Argon2id)
- Tenants: `Demo Perfume Store`, `Demo Hotel`, `Demo Marketing Agency` (active)
- Memberships: Owner, Admin, Member roles
- Knowledge Bases: 1 per tenant
- Data Sources: 1 document or website source per KB in `pending` status
- Source Pages & Ingestion Jobs: 0 (only created through real scraping/processing)

#### Verifying Sample Records
Inspect the seeded records in Neon PostgreSQL:
```sql
-- Verify Users
SELECT id, email, created_at FROM users WHERE email LIKE 'demo.%';

-- Verify Tenants
SELECT id, name, slug, status FROM tenants WHERE slug LIKE 'demo-%';

-- Verify Memberships
SELECT u.email, t.name AS tenant_name, tm.role
FROM tenant_memberships tm
JOIN users u ON u.id = tm.user_id
JOIN tenants t ON t.id = tm.tenant_id;

-- Verify Knowledge Bases
SELECT kb.id, kb.name, kb.status, t.name AS tenant_name
FROM knowledge_bases kb JOIN tenants t ON t.id = kb.tenant_id;

-- Verify Data Sources
SELECT ds.id, ds.source_type, ds.status, ds.original_filename, ds.source_url, t.name AS tenant_name
FROM data_sources ds JOIN tenants t ON t.id = ds.tenant_id;
```

---

## Running the Application

### Start the FastAPI API Server
```bash
uvicorn app.main:create_app --factory --reload --port 8000
```
Interactive OpenAPI documentation is available at: `http://localhost:8000/docs`

### Start the Background Ingestion Worker
Run the background worker in a separate terminal:
```bash
python -m app.workers.worker_runner
```
The worker will continuously poll for queued jobs, claim them atomically using `SELECT ... FOR UPDATE SKIP LOCKED`, execute extraction/scraping, update source records, and handle transient error retries.

---

## API Endpoints & Example Requests

### 1. Health Checks
- `GET /api/v1/health` – Returns `{ "status": "ok" }`
- `GET /api/v1/health/ready` – Validates database connection

```bash
curl http://localhost:8000/api/v1/health
```

### 2. User Registration & Login
```bash
# Register
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "SuperSecretPassword123"}'

# Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@example.com", "password": "SuperSecretPassword123"}'
# Response: { "access_token": "<TOKEN>", "token_type": "bearer" }
```

### 3. Create Tenant
```bash
curl -X POST http://localhost:8000/api/v1/auth/tenants \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"name": "Acme Corp", "slug": "acme-corp"}'
```

### 4. Knowledge Base Operations
```bash
# Create Knowledge Base
curl -X POST http://localhost:8000/api/v1/knowledge-bases \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"name": "Customer Support FAQ"}'

# List Knowledge Bases
curl -X GET http://localhost:8000/api/v1/knowledge-bases \
  -H "Authorization: Bearer <TOKEN>"
```

### 5. Submit Website for Ingestion
```bash
curl -X POST http://localhost:8000/api/v1/knowledge-bases/{kb_id}/websites \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com"}'
# Response HTTP 202:
# {
#   "source_id": "8fa3910c-...",
#   "job_id": "4b219f80-...",
#   "status": "queued",
#   "message": "Website ingestion queued successfully"
# }
```

### 6. Upload Document
```bash
curl -X POST http://localhost:8000/api/v1/knowledge-bases/{kb_id}/documents \
  -H "Authorization: Bearer <TOKEN>" \
  -F "file=@sample_manual.pdf"
# Response HTTP 202:
# {
#   "source_id": "90e1bc98-...",
#   "job_id": "18f4a273-...",
#   "status": "queued",
#   "filename": "sample_manual.pdf"
# }
```

### 7. Check Ingestion Job Status
```bash
curl -X GET http://localhost:8000/api/v1/ingestion-jobs/{job_id} \
  -H "Authorization: Bearer <TOKEN>"
# Response:
# {
#   "job_id": "18f4a273-...",
#   "source_id": "90e1bc98-...",
#   "status": "completed",
#   "attempts": 1,
#   "created_at": "...",
#   "started_at": "...",
#   "completed_at": "...",
#   "error_message": null
# }
```

### 8. List and Delete Sources
```bash
# List sources for KB
curl -X GET "http://localhost:8000/api/v1/knowledge-bases/{kb_id}/sources?page=1&page_size=20" \
  -H "Authorization: Bearer <TOKEN>"

# Get source details
curl -X GET http://localhost:8000/api/v1/sources/{source_id} \
  -H "Authorization: Bearer <TOKEN>"

# Delete source and associated files
curl -X DELETE http://localhost:8000/api/v1/sources/{source_id} \
  -H "Authorization: Bearer <TOKEN>"
```

---

## Document Extraction & OCR Limitations

- **Supported Formats:** PDF (`.pdf`), Microsoft Word (`.docx`), Plain Text (`.txt`), and Markdown (`.md`, `.markdown`).
- **PDF Extraction:** Handled via PyMuPDF. Extracts text page-by-page. Empty PDFs and corrupted files are flagged safely.
- **Scanned PDFs:** Scanned or image-only PDFs are detected and flagged with status `scanned_pdf`. OCR (optical character recognition) is out of scope for this phase and will be added in a subsequent pipeline stage.
- **DOCX Extraction:** Extracts all paragraphs and table contents into cleanly separated sections.
- **Plain Text / Markdown:** Automatically detects encodings using `chardet` (falling back to latin-1/UTF-8 with replacement) to prevent crashing on non-standard encodings.

---

## Worker Reliability & Crash Recovery

1. **Atomic Job Claiming:** The worker executes `SELECT ... FOR UPDATE SKIP LOCKED` so multiple parallel workers never process the same job.
2. **Lease Mechanism:** When a job is claimed, a lease timestamp (`lease_expires_at = now + JOB_LEASE_SECONDS`) is written. If a worker process crashes or VM terminates unexpectedly, another worker will safely reclaim the job once the lease expires.
3. **Exponential Backoff:** If transient network issues occur during crawling, jobs are retried up to `JOB_MAX_ATTEMPTS` with exponential delay (`JOB_RETRY_BASE_SECONDS * 2^(attempts-1)`).
4. **Controlled Deletion:** Deleting a source flags it as `deleting`, cancels any pending/active jobs, and deletes filesystem directories before removing database records.

---

## Oracle Cloud VM Deployment

### 1. Persistent Storage Setup
On Oracle Cloud Infrastructure (OCI), attach a persistent Block Volume to your compute VM:
```bash
# Format and mount the block volume (e.g. /dev/sdb to /mnt/chatbot_storage)
sudo mkfs.ext4 /dev/oracleoci/oraclevda1  # adjust device identifier
sudo mkdir -p /mnt/chatbot_storage
sudo mount /dev/oracleoci/oraclevda1 /mnt/chatbot_storage

# Ensure permissions allow the container user (UID 1001)
sudo chown -R 1001:1001 /mnt/chatbot_storage
```

Set `STORAGE_ROOT=/mnt/chatbot_storage/tenants` in your production environment.

### 2. Docker Deployment
Build and run the containerized API and Worker:
```bash
# Build Docker image
docker build -t business-chatbot-backend:latest .

# Run API container
docker run -d \
  --name chatbot-api \
  --restart unless-stopped \
  -p 8000:8000 \
  --env-file .env \
  -v /mnt/chatbot_storage/tenants:/app/storage/tenants \
  business-chatbot-backend:latest

# Run Worker container
docker run -d \
  --name chatbot-worker \
  --restart unless-stopped \
  --env-file .env \
  -v /mnt/chatbot_storage/tenants:/app/storage/tenants \
  business-chatbot-backend:latest \
  python -m app.workers.worker_runner
```

### 3. Backups & Disaster Recovery
- **Database:** Neon PostgreSQL includes continuous WAL archiving and automated point-in-time recovery.
- **File Storage:** Configure automated daily snapshots of the Oracle Cloud Block Volume through OCI Volume Backup Policies.

---

## Running the Automated Test Suite

All 94 unit and integration tests run in an isolated in-memory test environment:

```bash
# Run all tests
python -m pytest -v

# Run specific test modules
python -m pytest -v tests/test_tenant_isolation.py
python -m pytest -v tests/test_url_security.py
python -m pytest -v tests/test_worker_recovery.py
```
