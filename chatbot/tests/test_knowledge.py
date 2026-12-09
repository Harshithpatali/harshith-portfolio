from app.knowledge import Document, KnowledgeBase, chunk_text, html_to_text, query_category, tokenize

def test_chunk_text_overlaps_and_preserves_content():
    text = " ".join(f"word{i}" for i in range(1200))
    chunks = chunk_text(text, size=100, overlap=20)
    assert len(chunks) > 1
    assert "word0" in chunks[0]
    assert "word1199" in chunks[-1]

def test_html_to_text_removes_script_and_style():
    result = html_to_text("<h1>Harshith</h1><script>secret()</script><style>.x{}</style><p>Data science</p>")
    assert "Harshith" in result
    assert "Data science" in result
    assert "secret" not in result

def test_search_returns_source_metadata():
    kb = KnowledgeBase([
        Document("Harshith built a retail demand forecasting project with LightGBM.", "Résumé", "https://example.com/cv", "cv"),
        Document("Harshith studied applied mathematics.", "Education", "https://example.com/edu", "cv"),
    ])
    results = kb.search("retail demand forecasting LightGBM", limit=2)
    assert results
    assert results[0]["source"] == "Résumé"
    assert results[0]["url"] == "https://example.com/cv"

def test_experience_question_excludes_projects_and_skills():
    kb = KnowledgeBase([
        Document("Professional Experience: AI Evaluation Analyst at Innodata.", "Résumé · Professional Experience", "https://example.com/cv", "cv", "experience"),
        Document("FreshRetailNet demand forecasting project with LightGBM.", "FreshRetailNet", "https://example.com/project", "github", "project"),
        Document("Python, SQL, statistics and machine learning.", "Skills", "https://example.com/skills", "cv", "skills"),
    ])
    results = kb.search("Tell me about his experience", limit=5)
    assert results
    assert all(item["category"] == "experience" for item in results)
    assert all("Innodata" in item["text"] for item in results)

def test_tokenizer_keeps_technical_terms():
    terms = tokenize("FastAPI, PySpark, GPT-OSS 120B, PostgreSQL")
    assert "fastapi" in terms
    assert "pyspark" in terms
    assert "postgresql" in terms


def test_recruiter_role_fit_search_keeps_cross_domain_evidence():
    query = (
        "Assess Harshith's fit for a junior data scientist role requiring "
        "Python SQL statistics machine learning and deployed projects."
    )
    assert query_category(query) is None

    kb = KnowledgeBase([
        Document("Harshith worked as an AI Evaluation Analyst at Innodata, reviewing model quality.", "Experience", "https://example.com/experience", "cv", "experience"),
        Document("Harshith's skills include Python, SQL, statistics and machine learning.", "Skills", "https://example.com/skills", "cv", "skills"),
        Document("Harshith deployed a retail demand forecasting project using LightGBM.", "Retail project", "https://example.com/project", "github", "project"),
    ])
    results = kb.search(query, limit=5)
    assert {item["category"] for item in results} == {"experience", "skills", "project"}


def test_role_fit_always_includes_cv_sections_when_projects_dominate_scores():
    docs = [
        Document("Professional Experience: AI Evaluation Analyst at Innodata Inc. from Nov 2025 to Feb 2026. Independent Data Science Projects from Mar 2026 to Present.", "Résumé · Professional Experience", "https://example.com/experience", "cv", "experience"),
        Document("Python, SQL, statistics, hypothesis testing, machine learning, LightGBM and FastAPI.", "Résumé · Technical Skills", "https://example.com/skills", "cv", "skills"),
        Document("M.Sc. Applied Mathematics & Computing, Manipal Academy of Higher Education.", "Résumé · Education", "https://example.com/education", "cv", "education"),
    ]
    docs.extend(
        Document("Python SQL machine learning deployed data science project with dashboard and model evaluation.", f"Project {i}", f"https://example.com/project-{i}", "github", "project")
        for i in range(12)
    )
    kb = KnowledgeBase(docs)
    results = kb.search(
        "Assess Harshith's fit for a junior data scientist role requiring Python SQL statistics machine learning and deployed projects.",
        limit=6,
    )
    categories = {item["category"] for item in results}
    assert {"experience", "skills", "education"}.issubset(categories)
    assert any("Innodata" in item["text"] for item in results)
