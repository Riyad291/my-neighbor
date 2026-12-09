"""Single-process FastAPI app; local launch: python -m src.web.

Sessions stay in memory, expire after an hour, and are isolated by an opaque
HttpOnly cookie. Live chat sends messages to Anthropic; the demo does not.
"""
from dataclasses import dataclass, field
from pathlib import Path
import os
import secrets
import threading
import time
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import BenefitsAgent, LIMITATIONS
from .catalog import PROGRAMS, REVIEWED_ON, public_program
from .demo import GuidedDemoModel, SCENARIOS
from .stopping import load_policy

ROOT = Path(__file__).resolve().parent.parent
COOKIE = "navigator_session"


class ChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


@dataclass
class Session:
    agent: BenefitsAgent
    touched: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)
    transcript: list = field(default_factory=list)


def _no_screen(profile):
    raise RuntimeError("Eligibility estimates are turned off on this server (NEIGHBOR_LOW_MEMORY=1).")


def create_app(agent_factory=None, mode=None):
    load_dotenv(ROOT / ".env")
    live = bool(os.getenv("ANTHROPIC_API_KEY") and os.getenv("ANTHROPIC_MODEL"))
    selected_mode = mode or ("live" if live else "demo")
    # Free hosts with ~512 MB can't load PolicyEngine (~1 GB): skip eligibility estimates there.
    low_memory = os.getenv("NEIGHBOR_LOW_MEMORY") == "1"
    if agent_factory is None:
        def agent_factory():
            # The trained question-order model if one exists, else the fixed order.
            policy = load_policy()
            if low_memory:
                return BenefitsAgent(GuidedDemoModel(eligibility=False), screen=_no_screen, policy=policy)
            if selected_mode == "demo":
                return BenefitsAgent(GuidedDemoModel(), policy=policy)
            from .llm import ClaudeModel
            return BenefitsAgent(ClaudeModel(os.environ["ANTHROPIC_MODEL"]), policy=policy)
    app = FastAPI(title="NYC Benefits Navigator", docs_url="/api/docs")
    sessions, guard = {}, threading.Lock()
    app.state.sessions = sessions
    app.state.mode = selected_mode

    @app.middleware("http")
    async def security_headers(request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):
                return Response("Cross-origin request rejected", status_code=403)
        result = await call_next(request)
        result.headers["Cache-Control"] = "no-store"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Referrer-Policy"] = "no-referrer"
        result.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        return result

    def session_for(request, response):
        key = request.cookies.get(COOKIE)
        now = time.monotonic()
        with guard:
            for expired in [k for k, v in sessions.items() if now-v.touched > 3600 and not v.lock.locked()]:
                del sessions[expired]
            if key not in sessions:
                if len(sessions) >= 128:
                    raise HTTPException(503, "The demo is busy. Please try again shortly.")
                key = secrets.token_urlsafe(32)
                sessions[key] = Session(agent_factory())
                response.set_cookie(COOKIE, key, httponly=True, samesite="strict",
                                    secure=request.url.scheme == "https", max_age=3600)
            session = sessions[key]
            session.touched = now
        return session

    def view(session):
        return session.agent.snapshot() | {"messages": session.transcript.copy(), "mode": selected_mode}

    @app.get("/api/config")
    def config():
        return {"mode": selected_mode, "catalog_reviewed_on": REVIEWED_ON,
                "rules_year": 2025, "limitations": LIMITATIONS,
                "scenarios": [{k: item[k] for k in ("id", "title", "label", "text")} for item in SCENARIOS]}

    @app.get("/api/programs")
    def catalog():
        return {"programs": [public_program(item) for item in PROGRAMS]}

    @app.get("/api/session")
    def get_session(request: Request, response: Response):
        session = session_for(request, response)
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, "A reply is still being prepared.")
        try:
            return view(session)
        finally:
            session.lock.release()

    @app.post("/api/chat")
    def chat(payload: ChatInput, request: Request, response: Response):
        text = payload.message.strip()
        if not text:
            raise HTTPException(422, "Please describe your situation.")
        session = session_for(request, response)
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, "Please wait for the current reply.")
        try:
            if session.agent.state.turn >= 40:
                raise HTTPException(429, "Start a new conversation to continue.")
            # Recover failed model requests without retaining incomplete API history.
            import copy
            saved = copy.deepcopy((session.agent.messages, session.agent.state,
                                   session.agent.programs, session.agent.trace,
                                   session.agent._last_key, session.agent._last_screen,
                                   session.agent.screen_calls, session.agent.places, session.agent.nearby))
            try:
                reply = session.agent.reply(text)
            except Exception:
                (session.agent.messages, session.agent.state, session.agent.programs,
                 session.agent.trace, session.agent._last_key, session.agent._last_screen,
                 session.agent.screen_calls, session.agent.places, session.agent.nearby) = saved
                raise HTTPException(502, "We couldn't get a reply. Please try again; your previous conversation is intact.")
            session.transcript.extend([{"role": "user", "text": text}, {"role": "assistant", "text": reply}])
            return view(session)
        finally:
            session.lock.release()

    @app.post("/api/reset")
    def reset(request: Request, response: Response):
        session = session_for(request, response)
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, "Please wait for the current reply before resetting.")
        try:
            session.agent = agent_factory()
            session.transcript.clear()
            return view(session)
        finally:
            session.lock.release()

    @app.get("/")
    def index():
        return FileResponse(ROOT / "web" / "index.html")

    app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.web:app", host="127.0.0.1", port=8000)
