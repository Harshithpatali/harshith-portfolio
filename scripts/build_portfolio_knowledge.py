#!/usr/bin/env python3
"""Build a versioned PDF + JSON knowledge pack from public portfolio documentation.

The pack includes this portfolio's published pages and README files from public,
non-fork GitHub repositories. It intentionally does not download source code,
datasets, secrets, or arbitrary repository files.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, KeepTogether
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OWNER = "Harshithpatali"
API = "https://api.github.com"
MAX_README_CHARS = 50000

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip_depth += 1
        elif not self.skip_depth and tag in {"h1", "h2", "h3", "p", "li", "div", "section", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"} and self.skip_depth:
            self.skip_depth -= 1
        elif not self.skip_depth and tag in {"h1", "h2", "h3", "p", "li", "div", "section"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip_depth:
            value = re.sub(r"\s+", " ", data).strip()
            if value:
                self.parts.append(value)

def html_text(raw: str) -> str:
    parser = TextExtractor()
    parser.feed(raw)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(parser.parts)).strip()

def fetch(url: str, token: str = "") -> str | None:
    headers = {"User-Agent": "Harshith-Portfolio-Knowledge-Builder/1.0"}
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None

def category_for_heading(heading: str) -> str:
    value = heading.lower()
    if "experience" in value or "employment" in value or "work history" in value:
        return "experience"
    if "education" in value:
        return "education"
    if "skill" in value or "toolkit" in value:
        return "skills"
    if "certification" in value:
        return "certifications"
    if "project" in value or "case study" in value:
        return "project"
    if "summary" in value or "profile" in value:
        return "profile"
    return "general"

def resume_sections(raw: str, url: str) -> list[dict]:
    cleaned = re.sub(r"<(script|style|noscript)\b[^>]*>.*?</\1>", " ", raw, flags=re.I | re.S)
    matches = list(re.finditer(r"<h2\b[^>]*>(.*?)</h2>(.*?)(?=<h2\b|</main>)", cleaned, flags=re.I | re.S))
    docs = []
    for match in matches:
        heading = html_text(match.group(1)).strip()
        body = html_text(match.group(2))
        if body:
            docs.append({
                "source": f"Résumé · {heading}",
                "url": url,
                "kind": "cv",
                "category": category_for_heading(heading),
                "text": f"{heading}\n{body}",
            })
    return docs

def markdown_text(raw: str) -> str:
    value = raw.replace("\r", "")
    value = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", value)
    value = re.sub(r"<(https?://[^>]+)>", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", value)
    value = re.sub(r"^\s*[-*_]{3,}\s*$", "", value, flags=re.M)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return html.unescape(value).strip()

def collect_local_docs() -> list[dict]:
    docs = []
    base_url = f"https://github.com/{OWNER}/harshith-portfolio/blob/main/"
    for filename, label, category in [
        ("README.md", "Portfolio README", "profile"),
        ("index.html", "Portfolio homepage", "profile"),
        ("case-study-causal-ai.html", "Causal AI case study", "project"),
        ("case-study-freshretailnet.html", "FreshRetailNet case study", "project"),
        ("case-study-olist.html", "Brazilian E-commerce case study", "project"),
        ("sql-showcase.html", "SQL analytics showcase", "project"),
    ]:
        path = ROOT / filename
        if not path.is_file():
            continue
        raw = path.read_text(encoding="utf-8", errors="replace")
        text = html_text(raw) if path.suffix == ".html" else markdown_text(raw)
        if text:
            docs.append({
                "source": label,
                "url": base_url + filename,
                "kind": "portfolio",
                "category": category,
                "text": text,
            })

    resume_path = ROOT / "resume.html"
    if resume_path.is_file():
        docs.extend(resume_sections(
            resume_path.read_text(encoding="utf-8", errors="replace"),
            "https://github.com/Harshithpatali/harshith-portfolio/blob/main/resume.html",
        ))
    return docs

def collect_repository_docs(token: str) -> list[dict]:
    docs = []
    page = 1
    while page <= 5:
        url = f"{API}/users/{OWNER}/repos?type=public&per_page=100&page={page}&sort=updated"
        payload = fetch(url, token)
        if not payload:
            break
        try:
            repos = json.loads(payload)
        except json.JSONDecodeError:
            break
        if not repos:
            break
        for repo in repos:
            if repo.get("fork") or repo.get("name") == "harshith-portfolio":
                continue
            name = repo.get("name", "")
            branch = repo.get("default_branch") or "main"
            description = (repo.get("description") or "").strip()
            readme = None
            readme_name = None
            for candidate in ("README.md", "readme.md", "README.rst", "README.txt"):
                raw_url = f"https://raw.githubusercontent.com/{OWNER}/{name}/{branch}/{candidate}"
                content = fetch(raw_url)
                if content:
                    readme, readme_name = content, candidate
                    break
            text = markdown_text(readme or "")
            if not text and not description:
                continue
            if len(text) > MAX_README_CHARS:
                text = text[:MAX_README_CHARS] + "\n\n[README truncated for the portfolio knowledge pack.]"
            if description:
                text = f"{description}\n\n{text}".strip()
            docs.append({
                "source": f"GitHub project · {name}",
                "url": f"https://github.com/{OWNER}/{name}",
                "kind": "github",
                "category": "project",
                "text": text or description,
                "readme": readme_name,
            })
        if len(repos) < 100:
            break
        page += 1
    return docs

def build_pdf(docs: list[dict], output: Path) -> None:
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="PackTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=20, leading=24, textColor=colors.HexColor("#163a63"),
        alignment=TA_CENTER, spaceAfter=10,
    ))
    styles.add(ParagraphStyle(
        name="SourceHeading", parent=styles["Heading2"], fontSize=12,
        leading=15, textColor=colors.HexColor("#163a63"), spaceBefore=12,
        spaceAfter=4, keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="BodySmall", parent=styles["BodyText"], fontSize=8.3,
        leading=11, spaceAfter=3,
    ))
    story = [
        Paragraph("Harshith Devaraja — Portfolio Knowledge Pack", styles["PackTitle"]),
        Paragraph(
            "Compiled from published portfolio pages and public, non-fork GitHub repository documentation. "
            "This is a documentation snapshot, not a dump of source code or datasets.",
            styles["BodyText"],
        ),
        Spacer(1, 5 * mm),
        Paragraph(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", styles["BodyText"]),
        Paragraph(f"Sources included: {len(docs)}", styles["BodyText"]),
        PageBreak(),
    ]
    for index, doc in enumerate(docs, start=1):
        story.append(Paragraph(f"{index}. {escape(doc['source'])}", styles["SourceHeading"]))
        story.append(Paragraph(f'<link href="{escape(doc["url"], {chr(34): "&quot;"})}">{escape(doc["url"])}</link>', styles["BodySmall"]))
        story.append(Paragraph(
            f"Category: {escape(doc.get('category', 'general'))} · Source type: {escape(doc.get('kind', 'unknown'))}",
            styles["BodySmall"],
        ))
        for line in doc["text"].splitlines():
            line = line.strip()
            if not line:
                story.append(Spacer(1, 2))
                continue
            heading = re.match(r"^(#{1,3})\s+(.+)$", line)
            if heading:
                story.append(Paragraph(escape(heading.group(2)), styles["Heading3" if len(heading.group(1)) > 1 else "Heading2"]))
            else:
                line = re.sub(r"^[-*+]\s+", "• ", line)
                story.append(Paragraph(escape(line), styles["BodySmall"]))
        story.append(Spacer(1, 5 * mm))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.grey)
        canvas.drawString(18 * mm, 10 * mm, "Harshith Devaraja · Public portfolio documentation")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    output.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(
        str(output), pagesize=A4, rightMargin=17 * mm, leftMargin=17 * mm,
        topMargin=17 * mm, bottomMargin=17 * mm, title="Harshith Devaraja Portfolio Knowledge Pack",
        author="Harshith Devaraja",
    ).build(story, onFirstPage=footer, onLaterPages=footer)

def main():
    token = os.getenv("GITHUB_TOKEN", "")
    docs = collect_local_docs() + collect_repository_docs(token)
    if not docs:
        raise SystemExit("No portfolio documentation was collected; refusing to create an empty knowledge pack.")
    DATA.mkdir(parents=True, exist_ok=True)
    chatbot_data = ROOT / "chatbot" / "data"
    chatbot_data.mkdir(parents=True, exist_ok=True)
    json_path = chatbot_data / "portfolio_knowledge.json"
    pdf_path = DATA / "portfolio_knowledge.pdf"
    json_path.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_count": len(docs),
        "documents": docs,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    build_pdf(docs, pdf_path)
    print(f"Generated {pdf_path} ({pdf_path.stat().st_size:,} bytes)")
    print(f"Generated {json_path} ({json_path.stat().st_size:,} bytes)")
    print(f"Collected {len(docs)} source documents")

if __name__ == "__main__":
    main()
