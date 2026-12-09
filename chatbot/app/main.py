from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from groq import Groq
from pydantic import BaseModel, Field

from .knowledge import KnowledgeBase
from .prompts import SYSTEM_PROMPT

MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
MAX_MESSAGE_CHARS = 1600
MAX_HISTORY_MESSAGES = 8
RATE_LIMIT = 12
RATE_WINDOW_SECONDS = 60

app = FastAPI(
    title="Harshith AI · Personal Career Assistant",
    description="Evidence-grounded Q&A over Harshith Devaraja's published CV, portfolio and public GitHub projects.",
    version="1.0.0",
)

origins = [
    value.strip()
    for value in os.getenv(
        "ALLOWED_ORIGINS",
        "https://harshithpatali.github.io,https://harshithpatali.github.io/harshith-portfolio",
    ).split(",")
    if value.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

knowledge: KnowledgeBase | None = None
rate_events: dict[str, deque[float]] = defaultdict(deque)

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    history: list[ChatMessage] = Field(default_factory=list, max_length=MAX_HISTORY_MESSAGES)

def allow_request(client_ip: str) -> bool:
    now = time.monotonic()
    events = rate_events[client_ip]
    while events and now - events[0] > RATE_WINDOW_SECONDS:
        events.popleft()
    if len(events) >= RATE_LIMIT:
        return False
    events.append(now)
    return True

@app.on_event("startup")
def load_knowledge() -> None:
    global knowledge
    knowledge = KnowledgeBase.build()

@app.get("/")
def root():
    return {
        "name": "Harshith AI",
        "status": "ok",
        "model": MODEL,
        "knowledge_ready": bool(knowledge and knowledge.documents),
        "docs": "/docs",
    }

@app.get("/health")
def health():
    return {
        "status": "ok",
        "knowledge_ready": bool(knowledge and knowledge.documents),
        "indexed_chunks": len(knowledge.documents) if knowledge else 0,
        "model": MODEL,
    }

@app.post("/api/chat")
def chat(payload: ChatRequest, request: Request):
    if not allow_request(request.client.host if request.client else "unknown"):
        raise HTTPException(status_code=429, detail="Please wait a moment before sending another message.")
    if not knowledge or not knowledge.documents:
        raise HTTPException(status_code=503, detail="The career knowledge base is not ready yet.")

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="The assistant is not configured yet. Please try again later.")

    excerpts = knowledge.search(payload.message, limit=6)
    if not excerpts:
        return {
            "answer": "I don't have verified information about that in Harshith's published CV, portfolio or public GitHub repositories.",
            "sources": [],
            "model": MODEL,
        }

    evidence = "\n\n".join(
        f"[{item['source']}] ({item['url']})\n{item['text']}"
        for item in excerpts
    )
    messages = [{"role": "system", "content": SYSTEM_PROMPT + "\n\nKNOWLEDGE EXCERPTS:\n" + evidence}]
    for item in payload.history[-MAX_HISTORY_MESSAGES:]:
        messages.append({"role": item.role, "content": item.content})
    messages.append({"role": "user", "content": payload.message})

    try:
        completion = None
        last_error = None
        for attempt in range(3):
            try:
                client = Groq(api_key=api_key)
                completion = client.chat.completions.create(
                    model=MODEL,
                    messages=messages,
                    temperature=0.2,
                    max_completion_tokens=1200,
                )
                break
            except Exception as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
        if completion is None:
            raise last_error or RuntimeError("The AI provider did not return a completion.")
        answer = completion.choices[0].message.content or "I couldn't produce an answer from the available evidence."
    except Exception:
        raise HTTPException(status_code=502, detail="The AI service is temporarily unavailable. Please try again shortly.")

    sources = []
    seen = set()
    for item in excerpts:
        if item["source"] not in seen:
            seen.add(item["source"])
            sources.append({"title": item["source"], "url": item["url"]})
    return {"answer": answer, "sources": sources, "model": MODEL}
