from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import httpx
from bs4 import BeautifulSoup
from rank_bm25 import BM25Okapi
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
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

def clean_text(value: str) -> str:
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()

def html_to_text(raw: str) -> str:
    soup = BeautifulSoup(raw, "html.parser")
    for node in soup(["script", "style", "noscript", "svg"]):
        node.decompose()
    return clean_text(soup.get_text(" ", strip=True))

def chunk_text(text: str, size: int = 850, overlap: int = 120) -> list[str]:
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
            # The accessible resume.html remains a text-based fallback.
            pass
    return docs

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
                    ))
            except httpx.HTTPError:
                continue
    return docs

class KnowledgeBase:
    def __init__(self, documents: Iterable[Document]):
        self.documents: list[tuple[Document, str]] = []
        for document in documents:
            for chunk in chunk_text(document.text):
                self.documents.append((document, chunk))
        self.index = BM25Okapi([tokenize(chunk) or ["_empty_"] for _, chunk in self.documents]) if self.documents else None

    @classmethod
    def build(cls) -> "KnowledgeBase":
        docs = local_documents()
        docs.extend(github_documents())
        return cls(docs)

    def search(self, query: str, limit: int = 5) -> list[dict]:
        if not self.index or not self.documents or limit <= 0:
            return []
        tokens = tokenize(query)
        if not tokens:
            return []

        scores = self.index.get_scores(tokens)
        ranked = sorted(range(len(scores)), key=lambda i: float(scores[i]), reverse=True)

        # BM25 can assign exactly zero IDF to terms found in half of a tiny corpus.
        # In that sparse-corpus case, rank by query-token overlap instead of returning no evidence.
        if not any(float(scores[i]) > 0 for i in ranked):
            query_terms = set(tokens)
            ranked = sorted(
                range(len(self.documents)),
                key=lambda i: len(query_terms.intersection(tokenize(self.documents[i][1]))),
                reverse=True,
            )
            score_for = lambda i: float(len(query_terms.intersection(tokenize(self.documents[i][1]))))
        else:
            score_for = lambda i: float(scores[i])

        results = []
        seen = set()
        for idx in ranked:
            score = score_for(idx)
            if score <= 0:
                break
            document, chunk = self.documents[idx]
            identity = (document.source, chunk[:100])
            if identity in seen:
                continue
            seen.add(identity)
            results.append({
                "text": chunk,
                "source": document.source,
                "url": document.url,
                "kind": document.kind,
                "score": round(score, 4),
            })
            if len(results) >= limit:
                break
        return results
