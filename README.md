# ATHAR AI | أثر للذكاء الصحفي

> *"When a story quietly changes, we help you see how it changed, and when."*  
> *"حين يتغيّر الخبر بهدوء، نساعدك على رؤية كيف تغيّر ومتى."*  
> **ATHAR AI reveals what changed. Humans decide what it means.**

ATHAR AI is a bilingual (Arabic & English, full RTL/LTR) investigative journalism platform that discovers real archived versions of online articles, computes deterministic word/sentence/numeric/attribution/quote diffs, verifies every surfaced quote against exact character offsets and archive provenance, and drafts a concise editor memo grounded strictly in verified evidence.

---

## Architecture

### Backend (`backend/`)
- **FastAPI + Pydantic v2** (`app/main.py`, `app/schemas.py`)
- **Centralized Groq Configuration & Structured Outputs** (`app/config.py`, `app/services/groq_client.py`):
  - Uses `GROQ_PRIMARY_MODEL`, `GROQ_SECONDARY_MODEL`, `GROQ_CLASSIFIER_MODEL`, and `GROQ_MAX_RETRIES`.
  - Automatically dispatches `json_schema` (`strict: true`) on strict-capable Groq models (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`) and `json_object` + Pydantic validation on other configured models.
  - Exponential backoff, `Retry-After` handling, token & latency telemetry, and zero silent model switching during evaluation.
- **Security & SSRF Protection** (`app/security.py`):
  - Blocks `file://`, `localhost`, loopback (`127.0.0.1`, `::1`), private IP ranges (`10/8`, `172.16/12`, `192.168/16`), CGNAT (`100.64/10`), cloud metadata endpoints (`169.254.169.254`, `metadata.google.internal`), unsafe redirects (re-validated at every hop), 5 MB download caps, HTML sanitization, sliding-window IP rate limiting, and secret scrubbing in logs.
- **Real Archive Discovery** (`app/services/archive_discovery.py`):
  - Internet Archive Wayback Machine CDX API + Memento Link TimeMap + raw `id_` archived capture retrieval.
  - Chronological spread selection (up to 10 captures prioritizing digest transitions).
  - Genuine claim search via `TAVILY_API_KEY` or `BRAVE_SEARCH_API_KEY` only when configured (never invents URLs).
- **Content Extraction & Arabic NLP** (`app/services/extractor.py`, `app/services/arabic_nlp.py`):
  - `trafilatura` + `readability-lxml` fallback + HTML OpenGraph + JSON-LD (`NewsArticle`) parsing.
  - Strictly distinguishes `publication_date`, `modification_date`, and `capture_timestamp`.
  - Normalizes Arabic diacritics, tatweel, Alef variants, and Arabic-Indic digits (`٠-٩`) for matching while preserving exact unmodified text & character offsets for displayed evidence.
- **Matching, Deterministic Diff & 6-Step Verifier** (`app/services/matching.py`, `app/services/diff_engine.py`, `app/services/evidence_verifier.py`):
  - 64-bit SimHash + TF-IDF lexical alignment refuses to merge unrelated pages (e.g., soft-404s).
  - Deterministic diffing covers headlines, sentences, words, numbers, quotes, attributions, named entities, deletions, and additions.
  - 6-step evidence verifier drops any quote failing exact substring match, character offset match, provenance check, or deterministic consistency, logging failures to diagnostics.
- **Editor Memo & Export** (`app/services/memo_generator.py`):
  - Bilingual newsroom memo (`<= 150` words) with `Origin`, `Timeline`, `Key findings`, `Why it matters`, and `Limitations`.
  - Real downloads in Markdown (`.md`) and Arabic-capable PDF (`.pdf` via PyMuPDF Story).
- **Golden Set Evaluation (`/eval`)** (`backend/golden_set/golden_cases.json`, `app/services/evaluation.py`):
  - 36 manually curated bilingual Arabic & English cases measuring exact quote accuracy, precision, recall, false positive rate, Arabic matching, memo faithfulness, and model comparison.

### Frontend (`frontend/`)
- **Next.js 15 + TypeScript + Tailwind CSS v4 + Framer Motion + Lucide**
- Interactive modes: **Check**, **Trace**, **Compare**, **Eval** (`/eval`), and **Diagnostics**
- Instant `English | العربية` toggle with full RTL layout mirroring, Arabic date localization, and `ATHAR VERIFIED` seal.

---

## Setup & Running Locally

### 1. Environment Configuration
Copy `.env.example` to `.env` in the repository root and set your real Groq API key:
```env
GROQ_API_KEY=gsk_...
GROQ_PRIMARY_MODEL=openai/gpt-oss-20b
GROQ_SECONDARY_MODEL=openai/gpt-oss-120b
GROQ_CLASSIFIER_MODEL=openai/gpt-oss-20b
GROQ_MAX_RETRIES=3
```

### 2. Backend (FastAPI on `127.0.0.1:8008`)
```powershell
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8008 --reload
```

### 3. Frontend (Next.js on `localhost:3000`)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000` (and `http://localhost:3000/eval` for the evaluation dashboard).

### 4. Tests
```powershell
$env:PYTHONPATH="backend"
pytest backend/tests -v
```

---

## Known Limitations
1. **Archive Coverage Depends on External Crawlers**: If Wayback Machine or Memento has zero or only one archived snapshot of an article, ATHAR AI reports an honest empty state (or offers a single `live_url` comparison if one archive exists) and never simulates missing history.
2. **Claim Discovery Without Search Keys**: Automated URL discovery from free-text claims requires `TAVILY_API_KEY` or `BRAVE_SEARCH_API_KEY` in `.env`, or explicit candidate article URLs attached in the UI.
3. **Dense Multilingual Embeddings Optional**: `BAAI/bge-m3` semantic alignment is disabled by default (`ATHAR_ENABLE_SEMANTIC_EMBEDDINGS=false`) to prevent heavy model downloads and PyTorch startup overhead on modest hardware; default matching combines 64-bit SimHash, TF-IDF char n-grams, and Arabic-normalized lexical overlap.
4. **Cross-Lingual Diffs**: Alignment across translated Arabic/English versions flags story similarity via shared figures/entities, while exact quote verification operates monotonically within snapshots of the same language script.
5. **Groq Key Requirement**: Live inference (Stage 1 normalization, change taxonomy classification, secondary audit, and memo drafting) requires a valid `GROQ_API_KEY` on the backend.
