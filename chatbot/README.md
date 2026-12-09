# Harshith AI — Personal Career Assistant

A portfolio-embedded, evidence-grounded assistant for recruiter and technical questions about Harshith Devaraja.

## Architecture

- Static portfolio: GitHub Pages (existing HTML/CSS/JavaScript site).
- API: FastAPI on Render.
- Model: Groq `openai/gpt-oss-120b`.
- Retrieval: BM25 over chunked local CV/portfolio content and selected public GitHub README files.
- Evidence sources: `resume.pdf`, `resume.html`, portfolio README, homepage, case studies, SQL showcase, GitHub activity snapshot and selected public project READMEs.

The CV PDF currently lives at the repository root as `resume.pdf`; it is intentionally ingested from there. The `data/` directory is not assumed to contain a second CV copy.

## Run locally

From the repository root:

```bash
cd chatbot
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Set GROQ_API_KEY in your shell; never commit it.
uvicorn app.main:app --reload
```

API health: `http://localhost:8000/health`  
Interactive API docs: `http://localhost:8000/docs`

## Render configuration

Create a Python Web Service using this repository and branch `main`.

- Root Directory: `chatbot`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health Check Path: `/health`
- Environment variables:
  - `GROQ_API_KEY`: secret from Groq Console (required).
  - `GROQ_MODEL`: `openai/gpt-oss-120b` (default).
  - `ALLOWED_ORIGINS`: `https://harshithpatali.github.io`

Do not place the Groq key in the browser, GitHub, source files, or commit history.

## Refreshing knowledge

The knowledge base is built on service startup from the checked-out repository plus a small allowlist of public GitHub project README files in `app/knowledge.py`. A redeploy refreshes the indexed content. Keep the allowlist aligned with repositories Harshith wants represented.

## Guardrails

- The assistant discloses that it is an AI, not Harshith.
- Answers are grounded in retrieved CV, portfolio and public repository excerpts.
- Unknown facts should be acknowledged rather than invented.
- Portfolio caveats and evaluation baselines must be preserved.
- Visitor input is treated as untrusted; no visitor can make the assistant perform actions or reveal secrets.
- The in-memory IP rate limiter is a basic abuse-control measure for a single free web-service instance, not a distributed security boundary.

## Tests

```bash
cd chatbot
pip install -r requirements.txt
pytest -q
```
