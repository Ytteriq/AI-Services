# NexusRAG Multi-Tenant AI Platform Frontend

A production-grade, enterprise SaaS dashboard for multi-tenant Retrieval-Augmented Generation (RAG), built with **Next.js 14 (App Router)**, **TypeScript**, and **Tailwind CSS**.

---

## Architecture & Capabilities

- **Strict Multi-Tenant Isolation**: Automatically validates authenticated tenant boundaries via JWT session (`GET /api/v1/auth/me`). Clients never supply arbitrary or unverified tenant IDs.
- **Knowledge Management**:
  - **Documents (`/documents`)**: Drag-and-drop file upload (PDF, DOCX, TXT, Markdown) with real-time progress indicators, status lifecycle (`pending` → `processing` → `ready`), SHA-256 integrity inspection, and object deletion.
  - **Collections (`/collections`)**: Knowledge base partition creation, isolation mapping, and document groupings.
- **AI Assistant Playground (`/chat`)**:
  - Markdown-rendered responses with table support and code blocks.
  - Interactive source attribution cards showing document filename, chunk index, page number, and cross-encoder relevance scores.
  - Excerpt snippet view for verified prompt context.
  - Response telemetry: End-to-end latency, LLM model info, and prompt/completion token counts.
- **RAG Pipeline Debugger (`/rag-debug`)**:
  - Interactive stage-by-stage pipeline inspector powered by `POST /api/v1/chat/debug`.
  - Step 1: Dense Semantic Retrieval candidates (Qdrant Cloud, 384-d `all-MiniLM-L6-v2` cosine scores).
  - Step 2: Sparse Keyword Retrieval candidates (`rank_bm25.BM25Plus` scores).
  - Step 3: Reciprocal Rank Fusion (`RRF`, $k=60$) combined rank scores.
  - Step 4: Cross-Encoder Reranker (`cross-encoder/ms-marco-MiniLM-L-6-v2`) relevance ordering.
  - Step 5: Bounded Prompt Context assembly and token budget bounds.
  - Step 6: Groq LLM Generation (`openai/gpt-oss-120b`).
- **Telemetry & Analytics (`/analytics`)**:
  - Recharts visual telemetry: Component latency stack (Dense vs Sparse vs Reranker vs LLM), daily prompt/completion token consumption, and document format distribution.
- **Audit Logs (`/activity-logs`)**:
  - Live activity audit log tracing queries, ingestion jobs, authentication events, and request IDs.
- **Platform Settings (`/settings`)**:
  - Tenant organization profile, slug, backend AI engine configuration, and account details.

---

## Quick Start

### 1. Requirements
- Node.js 18.x or 20+
- Backend running at `http://localhost:8000`

### 2. Install Dependencies
```bash
cd frontend
npm install
```

### 3. Configure Environment
Create `.env.local`:
```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### 4. Run Development Server
```bash
npm run dev
```
Open [http://localhost:3000](http://localhost:3000) in your browser.

### 5. Production Build
```bash
npm run build
npm run start
```

---

## Demo Accounts

The login page includes 1-click preset buttons for pre-seeded tenant accounts:

| Role | Email | Password | Tenant |
|---|---|---|---|
| **Admin** | `demo.admin@example.com` | `DemoAdminPassword123!` | Demo Hotel |
| **Owner** | `demo.owner@example.com` | `DemoOwnerPassword123!` | Demo Perfume Store |

