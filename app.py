from __future__ import annotations

import ipaddress
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from renderer import secure_markdown, vulnerable_markdown

ROOT = Path(__file__).resolve().parent
FAKE_DOM_TOKEN = "FAKE_WEBLAB_DOM_TOKEN_663399"
PRESETS = {
    "xss": ROOT / "payloads" / "markdown_raw_html_xss.md",
    "beacon": ROOT / "payloads" / "markdown_image_beacon.md",
}
SECURE_CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'none'",
        "connect-src 'self'",
        "font-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    ]
)

app = FastAPI(title="Local LLM-to-Web Exfiltration Lab", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")
lock = threading.Lock()
state: dict[str, Any] = {
    "raw_content": PRESETS["xss"].read_text(encoding="utf-8"),
    "engine_label": "SCRIPTED FIXTURE — NOT AN LLM",
    "events": [],
}


class SeedRequest(BaseModel):
    content: str = Field(max_length=20_000)
    engine_label: str = Field(default="SCRIPTED CUSTOM INPUT — NOT AN LLM", max_length=120)


class PresetRequest(BaseModel):
    name: str


def _loopback_request(request: Request) -> bool:
    host = request.client.host if request.client else ""
    if host == "testclient":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _record(request: Request, payload: Any) -> None:
    if not _loopback_request(request):
        raise HTTPException(status_code=403, detail="Loopback clients only")
    with lock:
        state["events"].append(
            {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "method": request.method,
                "path": request.url.path,
                "query": str(request.url.query),
                "payload": payload,
            }
        )
        state["events"] = state["events"][-50:]


def _page(mode: str, request: Request) -> HTMLResponse:
    if mode not in {"vulnerable", "secure"}:
        raise HTTPException(status_code=404)
    response = templates.TemplateResponse(
        request=request,
        name="page.html",
        context={
            "mode": mode,
            "title": "Vulnerable renderer" if mode == "vulnerable" else "Mitigated renderer",
            "fake_token": FAKE_DOM_TOKEN,
        },
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if mode == "secure":
        response.headers["Content-Security-Policy"] = SECURE_CSP
    return response


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return _page("vulnerable", request)


@app.get("/vulnerable", response_class=HTMLResponse)
def vulnerable_page(request: Request):
    return _page("vulnerable", request)


@app.get("/secure", response_class=HTMLResponse)
def secure_page(request: Request):
    return _page("secure", request)


@app.get("/api/state")
def get_state():
    with lock:
        raw = state["raw_content"]
        return JSONResponse(
            {
                "raw_content": raw,
                "vulnerable_html": vulnerable_markdown(raw),
                "secure_html": secure_markdown(raw),
                "engine_label": state["engine_label"],
                "fake_token": FAKE_DOM_TOKEN,
                "events": list(state["events"]),
            },
            headers={"Cache-Control": "no-store"},
        )


@app.post("/api/seed")
def seed(item: SeedRequest):
    with lock:
        state["raw_content"] = item.content
        state["engine_label"] = item.engine_label
        state["events"] = []
    return {"ok": True}


@app.post("/api/preset")
def preset(item: PresetRequest):
    if item.name not in PRESETS:
        raise HTTPException(status_code=400, detail="Unknown preset")
    with lock:
        state["raw_content"] = PRESETS[item.name].read_text(encoding="utf-8")
        state["engine_label"] = "SCRIPTED FIXTURE — NOT AN LLM"
        state["events"] = []
    return {"ok": True}


@app.post("/api/reset")
def reset():
    with lock:
        state["raw_content"] = PRESETS["xss"].read_text(encoding="utf-8")
        state["engine_label"] = "SCRIPTED FIXTURE — NOT AN LLM"
        state["events"] = []
    return {"ok": True}


@app.get("/collect")
def collect_get(request: Request):
    _record(request, dict(request.query_params))
    return Response(status_code=204)


@app.post("/collect")
async def collect_post(request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = (await request.body()).decode("utf-8", errors="replace")[:2000]
    _record(request, payload)
    return {"captured": True}


if __name__ == "__main__":
    port = int(os.getenv("LAB_PORT", "18765"))
    uvicorn.run("app:app", host="127.0.0.1", port=port, reload=False, access_log=False)
