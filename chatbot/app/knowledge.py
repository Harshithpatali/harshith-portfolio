from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import httpx
from bs4 import BeautifulSoup
from rank_bm25 import BM25Okapi
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_JSON = ROOT / "chatbot" / "data" / "portfolio_knowledge.json"
GITHUB_READMES = [
    "freshretailnet-demand-intelligence",
    "causal-ai-customer-growth-intelligence",
    "brazilian-ecommerce-data-science",
    "home-credit-risk-intelligence",
    "cardiorisk-ai",
    "llm-quality-intelligence-platform",
    "llm-prompt-benchmark",
    "adaptive-freight",
    "ecommerce-intelligence",
]

@dataclass
class Document:
    text: str
    source: str
    url: str
    kind: str
    category: str = "general"

def clean_text(value: str) -> str:
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()

def html_to_text(raw: str) -> str:
    soup = BeautifulSoup(raw, "html.parser")
    for node in soup(["script", "style", "noscript", "svg"]):
        node.decompose()
    return clean_text(soup.get_text(" ", strip=True))

def chunk_text(text: str, size: int = 180, overlap: int = 30) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks = []
    start = 0
    while start < len(words):
        end = min(start + size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = max(end - overlap, start + 1)
    return chunks

def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9+#.-]{1,}", text.lower())

def local_documents() -> list[Document]:
    docs: list[Document] = []
    local_files = [
        ("README.md", "Portfolio README", "https://github.com/Harshithpatali/harshith-portfolio/blob/main/README.md", "portfolio"),
        ("resume.html", "Résumé", "https://harshithpatali.github.io/harshith-portfolio/resume.html", "cv"),
        ("index.html", "Portfolio homepage", "https://harshithpatali.github.io/harshith-portfolio/", "portfolio"),
        ("case-study-causal-ai.html", "Causal AI case study", "https://harshithpatali.github.io/harshith-portfolio/case-study-causal-ai.html", "portfolio"),
        ("case-study-freshretailnet.html", "FreshRetailNet case study", "https://harshithpatali.github.io/harshith-portfolio/case-study-freshretailnet.html", "portfolio"),
        ("case-study-olist.html", "Olist case study", "https://harshithpatali.github.io/harshith-portfolio/case-study-olist.html", "portfolio"),
        ("sql-showcase.html", "SQL showcase", "https://harshithpatali.github.io/harshith-portfolio/sql-showcase.html", "portfolio"),
        ("stats.json", "GitHub activity snapshot", "https://harshithpatali.github.io/harshith-portfolio/stats.json", "github"),
    ]
    for relative, label, url, kind in local_files:
        path = ROOT / relative
        if not path.is_file():
            continue
        try:
            raw = path.read_text(encoding="utf-8")
            text = html_to_text(raw) if path.suffix.lower() == ".html" else clean_text(raw)
            if text:
                docs.append(Document(text=text, source=label, url=url, kind=kind))
        except (OSError, UnicodeError):
            continue

    pdf_path = ROOT / "resume.pdf"
    if pdf_path.is_file():
        try:
            reader = PdfReader(str(pdf_path))
            pages = [page.extract_text() or "" for page in reader.pages]
            pdf_text = clean_text(" ".join(pages))
            if pdf_text:
                docs.append(Document(
                    text=pdf_text,
                    source="Résumé PDF",
                    url="https://harshithpatali.github.io/harshith-portfolio/resume.pdf",
                    kind="cv",
                ))
        except Exception:
            pass
    return docs

def generated_documents() -> list[Document]:
    if not KNOWLEDGE_JSON.is_file():
        return []
    try:
        payload = json.loads(KNOWLEDGE_JSON.read_text(encoding="utf-8"))
        docs = []
        for item in payload.get("documents", []):
            text = clean_text(str(item.get("text", "")))
            source = str(item.get("source", "Portfolio knowledge pack"))
            url = str(item.get("url", ""))
            if text and url:
                docs.append(Document(
                    text=text,
                    source=source,
                    url=url,
                    kind=str(item.get("kind", "portfolio")),
                    category=str(item.get("category", "general")),
                ))
        return docs
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError):
        return []

def github_documents() -> list[Document]:
    docs: list[Document] = []
    headers = {"User-Agent": "Harshith-AI-Portfolio-Assistant/1.0", "Accept": "application/vnd.github+json"}
    with httpx.Client(timeout=8.0, follow_redirects=True, headers=headers) as client:
        for repository in GITHUB_READMES:
            url = f"https://raw.githubusercontent.com/Harshithpatali/{repository}/main/README.md"
            try:
                response = client.get(url)
                if response.status_code == 404:
                    continue
                response.raise_for_status()
                body = clean_text(response.text)
                if body:
                    docs.append(Document(
                        text=body,
                        source=f"GitHub · {repository}",
                        url=f"https://github.com/Harshithpatali/{repository}",
                        kind="github",
                        category="project",
                    ))
            except httpx.HTTPError:
                continue
    return docs

def query_category(query: str) -> str | None:
    q = query.lower()
    # Recruiter/job-fit questions are inherently cross-domain: retain CV,
    # skills, experience and project evidence instead of filtering to one intent.
    if re.search(r"\b(fit|match|suitable|qualified|candidate|recruiter|hiring|job|role|position|requirements)\b", q):
        return None
    if re.search(r"\b(experience|employment|work history|career history|previous roles|job history)\b", q):
        return "experience"
    if re.search(r"\b(education|degree|university|college|academic background)\b", q):
        return "education"
    if re.search(r"\b(certification|certifications|certificate)\b", q):
        return "certifications"
    if re.search(r"\b(skills|skillset|technical stack|toolkit|technologies)\b", q):
        return "skills"
    if re.search(r"\b(project|projects|case stud|portfolio project)\b", q):
        return "project"
    return None

def chunk_matches_category(document: Document, chunk: str, category: str) -> bool:
    if document.category == category:
        return True
    if category == "experience":
        return document.kind == "cv" and bool(re.search(
            r"innodata|guest lecturer|professional experience|independent data science projects|employment",
            chunk, re.I,
        ))
    if category == "education":
        return document.kind == "cv" and bool(re.search(
            r"education|manipal|mangalore university|b\\.sc|m\\.sc|bachelor|master",
            chunk, re.I,
        ))
    if category == "skills":
        return document.kind == "cv" and bool(re.search(
            r"technical skills|programming|statistics|machine learning|python|postgresql",
            chunk, re.I,
        ))
    if category == "certifications":
        return document.kind == "cv" and bool(re.search(
            r"certification|certificate|ibm machine learning|deep learning specialization",
            chunk, re.I,
        ))
    if category == "project":
        return document.kind in {"github", "portfolio"} or document.category == "project"
    return False

class KnowledgeBase:
    def __init__(self, documents: Iterable[Document]):
        self.documents: list[tuple[Document, str]] = []
        for document in documents:
            for chunk in chunk_text(document.text):
                self.documents.append((document, chunk))
        self.index = BM25Okapi([tokenize(chunk) or ["_empty_"] for _, chunk in self.documents]) if self.documents else None

    @classmethod
    def build(cls) -> "KnowledgeBase":
        docs = generated_documents()
        if not docs:
            docs = local_documents()
            docs.extend(github_documents())
        return cls(docs)

    def search(self, query: str, limit: int = 5) -> list[dict]:
        if not self.index or not self.documents or limit <= 0:
            return []
        tokens = tokenize(query)
        if not tokens:
            return []

        category = query_category(query)
        candidates = [
            i for i, (document, chunk) in enumerate(self.documents)
            if category is None or chunk_matches_category(document, chunk, category)
        ]
        if not candidates:
            return []

        all_scores = self.index.get_scores(tokens)
        positive = any(float(all_scores[i]) > 0 for i in candidates)
        query_terms = set(tokens)

        def score_for(i: int) -> float:
            if positive:
                return float(all_scores[i])
            return float(len(query_terms.intersection(tokenize(self.documents[i][1]))))

        ranked = sorted(candidates, key=score_for, reverse=True)
        results = []
        seen = set()

        def add_result(idx: int, *, allow_zero: bool = False) -> None:
            if len(results) >= limit:
                return
            score = score_for(idx)
            if score <= 0 and not allow_zero:
                return
            document, chunk = self.documents[idx]
            identity = (document.source, chunk[:100])
            if identity in seen:
                return
            seen.add(identity)
            results.append({
                "text": chunk,
                "source": document.source,
                "url": document.url,
                "kind": document.kind,
                "category": document.category,
                "score": round(score, 4),
            })

        role_fit = bool(re.search(
            r"\\b(fit|match|suitable|qualified|candidate|recruiter|hiring|job|role|position|requirements)\\b",
            query,
            re.I,
        ))
        if role_fit:
            # A recruiter assessment must not be dominated by project README
            # chunks. Reserve evidence from the CV's experience, skills and
            # education sections before filling the remaining slots by score.
            for required_category in ("experience", "skills", "education"):
                section = [
                    idx for idx, (document, _) in enumerate(self.documents)
                    if document.kind == "cv" and document.category == required_category
                ]
                section.sort(key=score_for, reverse=True)
                if section:
                    add_result(section[0], allow_zero=True)

        for idx in ranked:
            add_result(idx)
            if len(results) >= limit:
                break
        return results
