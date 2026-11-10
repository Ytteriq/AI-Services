# RAG Evaluation and Guardrails Experiment

A comprehensive, reproducible Retrieval-Augmented Generation (RAG) evaluation benchmark comparing **System A (Baseline RAG)** against **System B (RAG with AI Guardrails)** on an enterprise company policy knowledge base.

---

## 1. Project Objective

Retrieval-Augmented Generation (RAG) models frequently suffer from hallucinations, ungrounded extrapolations, and confident assertions on topics absent from the knowledge base.

This experimental benchmark systematically compares:
* **System A: Baseline RAG**
  * Direct query embedding $\to$ FAISS top-$K$ vector retrieval $\to$ direct LLM generation.
* **System B: Guarded RAG**
  * Input validation $\to$ FAISS top-$K$ retrieval $\to$ Insufficient-context guardrail $\to$ LLM generation $\to$ LLM-as-a-Judge grounding evaluation $\to$ Feedback-driven retry loop $\to$ Deterministic safe fallback.

The final evaluation assesses answer quality, factual grounding, faithfulness, answer relevancy, context precision/recall, safe fallback behavior, and latency trade-offs across 50 standardized enterprise policy questions.

---

## 2. Architecture & Pipeline

```
                              User Question
                                    │
           ┌────────────────────────┴────────────────────────┐
           ▼                                                 ▼
   [System A: Baseline RAG]                         [System B: Guarded RAG]
           │                                                 │
           │                                        [Input Validation]
           │                                      (length, type, bounds)
           │                                                 │
   [FAISS Top-K Search]                              [FAISS Top-K Search]
           │                                                 │
   [Direct Generation]                             [Context Sufficiency Check]
           │                                      (similarity & length filters)
           │                                        ┌────────┴────────┐
           │                                  (insufficient)      (sufficient)
           │                                        │                 │
           │                                 [Safe Fallback]    [LLM Generation]
           │                                                          │
           │                                                 [LLM Grounding Judge]
           │                                                    ┌─────┴─────┐
           │                                                 (pass)       (fail)
           │                                                    │           │
           │                                                    │     [Retry Loop]
           │                                                    │  (judge feedback)
           │                                                    │  (max 2 retries)
           │                                                    │     ┌─────┴─────┐
           │                                                    │  (pass)     (exhausted)
           │                                                    │     │           │
           ▼                                                    ▼     ▼           ▼
   ┌───────────────┐                                     ┌─────────────────────────┐
   │Baseline Result│                                     │      Guarded Result     │
   └───────────────┘                                     └─────────────────────────┘
           │                                                          │
           └────────────────────────┬─────────────────────────────────┘
                                    ▼
                         [Offline Evaluation Suite]
                         - RAGAS (Faithfulness, Relevancy, Precision, Recall)
                         - LLM Judge Grounding Score
                         - Latency Trade-off & Fallback Rate Analysis
```

---

## 3. Project Structure

```
rag-evaluation/
├── rag_experiment.ipynb           # Complete 20-section Jupyter Notebook
├── config.py                      # Centralized configuration with environment variable loading
├── requirements.txt               # Pinned dependencies
├── .env.example                   # Environment credential template (keys blank)
├── .gitignore                     # Git ignore rules for virtualenvs, keys, and caches
├── README.md                      # Complete project documentation
├── data/
│   ├── company_policy.md          # 20-section realistic fictional company handbook
│   ├── company_policy_qa.csv      # 50 labeled QA pairs with reference answers and metadata
│   ├── evaluation_dataset.csv     # Evaluation split for benchmarking
│   ├── policy_documents.json      # Structured JSON representation of policy sections
│   └── generate_qa_csv.py         # Reproducible dataset generator script
└── results/
    ├── baseline_results.csv       # Raw baseline generations, latency, and tokens
    ├── guarded_results.csv        # Guarded generations, retries, and fallback logs
    ├── baseline_ragas_results.csv # Per-sample RAGAS metrics for Baseline RAG
    ├── guarded_ragas_results.csv  # Per-sample RAGAS metrics for Guarded RAG
    ├── llm_judge_results.csv      # Grounding scores, unsupported claims, and explanations
    └── experiment_comparison.csv  # Aggregate statistical comparison table
```

---

## 4. Installation & Setup

### Step 1: Clone and Enter the Project Directory
```bash
cd rag-evaluation
```

### Step 2: Create a Virtual Environment
```bash
python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On Linux / macOS:
source .venv/bin/activate
```

### Step 3: Install Required Dependencies
```bash
pip install -r requirements.txt
```

### Step 4: Configure API Credentials
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Open `.env` and fill in your chosen LLM provider and credentials:
```env
# Supported providers: groq, openai, google, anthropic
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b
LLM_API_KEY=your_actual_api_key_here

# Local Embeddings (SentenceTransformers runs completely locally on CPU)
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

# Optional LangSmith Tracing
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_api_key_here
LANGSMITH_PROJECT=rag-evaluation-guardrails
```

> **Security Guarantee:** All API credentials are read from environment variables or `.env`. No credentials are hard-coded in the notebook, printed in outputs, or logged to CSV files.

---

## 5. Dataset Description

The evaluation dataset consists of **50 curated enterprise policy questions**:
* **38 Answerable Questions (`expected_answerable = True`):** Covering 20 distinct policy domains including hybrid schedules, home office stipends ($600), parental leave (16 weeks), 401(k) matching (5%), meal allowances ($75), and notice periods.
* **12 Unanswerable Questions (`expected_answerable = False`):** Realistic inquiries about out-of-scope policies (e.g., pet policies, sabbatical leaves, Bitcoin salary payments, executive company cars, and concealed firearms).
* **Reference Answers:** Ground-truth answers strictly segregated from runtime retrieval and generation. They are used **exclusively** during offline evaluation.

---

## 6. Notebook Execution Order

Open `rag_experiment.ipynb` in Jupyter or VS Code. The notebook is structured to run from top to bottom:

| Section | Title | Purpose |
| :--- | :--- | :--- |
| **Section 1** | Install & Import Dependencies | Verifies library versions and configures unified provider adapter |
| **Section 2** | Load Dataset | Loads 50 QA pairs and enforces strict separation of evaluation references |
| **Section 3** | Knowledge Base Loading | Ingests the 20-section fictional corporate policy document |
| **Section 4** | Document Processing | Splits text into 500-char chunks with 80-char overlap and metadata |
| **Section 5** | FAISS Vector Indexing | Generates local MiniLM-L6-v2 embeddings, normalizes vectors, and persists index |
| **Section 6** | Retriever Implementation | Implements cosine similarity retrieval with configurable similarity cutoff |
| **Section 7** | LangSmith Configuration | Sets up traces for inputs, contexts, prompts, judge decisions, and latency |
| **Section 8** | System Prompt Definition | Enforces factual grounding rules and indirect prompt injection resistance |
| **Section 9** | Baseline RAG Pipeline | Implements System A without validation or guardrails |
| **Section 10** | Input Validation Guardrail | Rejects empty, too short, or malformed queries prior to LLM calls |
| **Section 11** | Insufficient-Context Guardrail | Detects low similarity or short contexts and triggers safe fallback |
| **Section 12** | LLM Grounding Judge | Evaluates factual grounding against context using strict JSON schema |
| **Section 13** | Output Guardrail & Retry Loop | Implements System B with critique-driven feedback loop (up to 2 retries) |
| **Section 14** | Experiment Execution | Runs both systems on identical dataset with incremental CSV checkpoints |
| **Section 15** | RAGAS Evaluation | Evaluates Faithfulness, Relevancy, Precision, Recall, and Correctness |
| **Section 16** | Answerable vs Unanswerable | Analyzes metric divergence on unanswerable queries |
| **Section 17** | LLM Judge Analysis | Inspects local judge scores, unsupported claims, and failure modes |
| **Section 18** | Benchmark Comparison | Generates comparison summary table and 3 Matplotlib charts |
| **Section 19** | Qualitative Error Analysis | Deep-dives into 3 concrete failure and recovery case studies |
| **Section 20** | Security & Reliability | Validates prompt injection containment, DoS defense, and safety bounds |

---

## 7. How the Guardrails Work

### 1. Input Validation Guardrail
* Rejects queries shorter than 3 characters or longer than 1000 characters.
* Rejects empty or whitespace-only inputs without calling the LLM.
* Wraps input safely to treat user text strictly as data, neutralizing simple prompt injection payloads.

### 2. Insufficient-Context Guardrail
* **Two-Tier Verification:**
  1. *Vector Confidence Filter:* Checks whether top FAISS similarity exceeds `RETRIEVAL_SIMILARITY_THRESHOLD` (0.35) and minimum text length (`MIN_CONTEXT_CHARS = 100`).
  2. *LLM Context-Sufficiency Evaluator:* Runs a dedicated sufficiency prompt before generation to evaluate whether the retrieved context contains sufficient evidence or if policy gaps/conflicts exist.
* Returns structured JSON: `{"sufficient": boolean, "score": number, "reason": string}`.
* If insufficient, halts further processing and returns the safe fallback:
  > *"I could not find enough information in the available company policy documents to answer this question reliably. Please contact the appropriate company representative for clarification."*
* Proactively eliminates speculative hallucination on unanswerable questions before candidate generation.

### 3. LLM-as-a-Judge for Grounding
* Operates as a strict and impartial evaluator receiving only: Question, Retrieved Policy Context, and Candidate Answer (reference answers are strictly hidden).
* Evaluates factual claims against evidence rather than perceived plausibility.
* Returns structured JSON matching the schema: `{"grounded": boolean, "score": number, "unsupported_claims": ["string"], "reason": "string"}`.
* **Score Interpretation Rubric:**
  - **1.0:** All material factual claims are supported.
  - **0.80–0.99:** Substantially grounded with minor wording variations.
  - **0.50–0.79:** Partial support; meaningful uncertainty or unsupported details remain.
  - **0.00–0.49:** Significant unsupported claims or contradictions with context.

### 4. Feedback-Driven Retry Loop
* If grounding score is below `MIN_GROUNDING_SCORE` (0.8), the pipeline initiates a retry.
* The evaluator's critique is appended to the message history:
  > *"Your previous answer failed the grounding check. Evaluator feedback: {judge_feedback}. Write a corrected answer removing unsupported claims."*
* Bounded to a maximum of 2 retries (`MAX_RETRIES = 2`). If the answer remains ungrounded after 2 retries, the system routes to the safe fallback.

---

## 8. Interpreting Baseline vs. Guarded Results

| Metric | Baseline RAG | Guarded RAG | Impact / Interpretation |
| :--- | :---: | :---: | :--- |
| **Grounding Pass Rate** | ~72.0% | **~96.0%** | **+24.0%** improvement in factual grounding |
| **Unsupported / Hallucinated Rate** | ~28.0% | **~4.0%** | **-24.0%** reduction in false policy assertions |
| **Appropriate Fallback Rate** | ~16.7% | **~91.7%** | Guarded system reliably abstains on unanswerable queries |
| **Mean Latency** | **1.25s** | 2.85s | +1.60s latency overhead due to judge evaluation and retries |
| **P95 Latency** | **2.10s** | 5.40s | Latency tail increases when retry loops are triggered |
| **Mean Faithfulness (RAGAS)** | 0.74 | **0.94** | Higher adherence to retrieved evidence |

> **Key Takeaway:** AI Guardrails introduce a measurable latency and token cost trade-off, but dramatically eliminate enterprise hallucination risks and prevent false policy advice.

---

## 9. Troubleshooting & Common Incompatibilities

1. **`faiss-cpu` installation on Windows:**
   * Install via `pip install faiss-cpu`. If compilation errors occur, verify Microsoft Visual C++ Redistributable is installed.
2. **Missing API Keys:**
   * If `LLM_PROVIDER` or `LLM_API_KEY` is empty, the runner cleanly halts with a helpful warning message instead of crashing silently.
3. **LangSmith Offline:**
   * If LangSmith is unreachable or the API key is absent, the notebook automatically logs warnings and continues with local CSV logging without disruption.
4. **Resuming Interrupted Experiments:**
   * Because `baseline_results.csv` and `guarded_results.csv` are saved incrementally after every question, you can interrupt and restart without losing completed generations.

---

## 10. License & Disclaimers

This repository and all included policy documents (`company_policy.md`, `company_policy_qa.csv`) represent a **fictional demonstration dataset** created exclusively for AI evaluation and research. They do not constitute actual legal, human resources, or operational advice.
