from app.knowledge import Document, KnowledgeBase, chunk_text, html_to_text, tokenize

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

def test_tokenizer_keeps_technical_terms():
    terms = tokenize("FastAPI, PySpark, GPT-OSS 120B, PostgreSQL")
    assert "fastapi" in terms
    assert "pyspark" in terms
    assert "postgresql" in terms
