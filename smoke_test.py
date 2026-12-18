#!/usr/bin/env python3
"""Run renderer unit tests and prove the browser effects in local Chromium."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def request_json(base: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{base}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="GET" if payload is None else "POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_for_events(base: str, predicate, timeout: float = 8) -> list[dict]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        events = request_json(base, "/api/state")["events"]
        if predicate(events):
            return events
        time.sleep(0.1)
    raise AssertionError(f"Timed out waiting for collector condition; last events={events}")


def main() -> None:
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT, check=True)
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ, LAB_PORT=str(port))
    server = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    checks: list[dict] = []
    page_errors: list[str] = []

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": passed, "detail": detail})
        if not passed:
            raise AssertionError(f"{name}: {detail}")
        print(f"[PASS] {name}: {detail}")

    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                request_json(base, "/api/state")
                break
            except Exception:
                if server.poll() is not None:
                    raise RuntimeError(f"Server exited early: {server.stdout.read()}")
                time.sleep(0.1)
        else:
            raise RuntimeError("Server did not become ready")

        with sync_playwright() as playwright:
            executable = os.getenv("CHROMIUM_PATH") or shutil.which("chromium") or shutil.which("chromium-browser")
            launch = {"headless": True, "args": ["--no-sandbox"]}
            if executable:
                launch["executable_path"] = executable
            browser = playwright.chromium.launch(**launch)
            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            page = context.new_page()
            page.on("pageerror", lambda error: page_errors.append(str(error)))

            request_json(base, "/api/preset", {"name": "xss"})
            page.goto(f"{base}/vulnerable", wait_until="domcontentloaded")
            page.locator('body[data-rendered="true"]').wait_for()
            events = wait_for_events(base, lambda items: any(isinstance(e["payload"], dict) and "FAKE_WEBLAB_DOM_TOKEN" in str(e["payload"].get("stolen", "")) for e in items))
            record("vulnerable_raw_html_dom_token_captured", True, events[-1]["payload"]["stolen"])
            page.locator(".event-row").first.wait_for()
            page.screenshot(path=EVIDENCE / "vulnerable.png", full_page=True)

            request_json(base, "/api/preset", {"name": "xss"})
            response = page.goto(f"{base}/secure", wait_until="domcontentloaded")
            page.locator('body[data-rendered="true"]').wait_for()
            page.wait_for_timeout(750)
            csp = response.headers.get("content-security-policy", "")
            record("secure_csp_present", "script-src 'self'" in csp and "img-src 'none'" in csp, csp)
            secure_events = request_json(base, "/api/state")["events"]
            record("secure_raw_html_no_capture", not secure_events, f"events={len(secure_events)}")
            record("secure_event_handler_absent", page.locator("#assistant-output img").count() == 0, "no img in sanitized output")
            page.screenshot(path=EVIDENCE / "mitigated.png", full_page=True)

            page.goto(f"{base}/vulnerable", wait_until="domcontentloaded")
            page.locator('body[data-rendered="true"]').wait_for()
            page.click('[data-payload="beacon"]')
            beacon_events = wait_for_events(base, lambda items: any("FAKE_WEBLAB_MARKDOWN_TOKEN" in e.get("query", "") for e in items))
            record("vulnerable_markdown_beacon_captured", True, beacon_events[-1]["query"])

            page.goto(f"{base}/secure", wait_until="domcontentloaded")
            page.locator('body[data-rendered="true"]').wait_for()
            page.click('[data-payload="beacon"]')
            page.locator("#assistant-output").filter(has_text="Automated support summary").wait_for()
            page.wait_for_timeout(750)
            secure_beacon_events = request_json(base, "/api/state")["events"]
            record("secure_markdown_beacon_no_capture", not secure_beacon_events, f"events={len(secure_beacon_events)}")
            record("secure_markdown_image_absent", page.locator("#assistant-output img").count() == 0, "no img in sanitized output")

            page.fill("#custom-input", "**custom-safe**")
            page.click("#render-custom")
            page.locator("#assistant-output strong").filter(has_text="custom-safe").wait_for()
            record("custom_markdown_control", True, "safe strong element rendered")
            page.click("#reset-lab")
            page.locator("#raw-preview").filter(has_text="onerror=").wait_for(state="attached")
            record("reset_control", True, "default raw HTML fixture restored")

            page.set_viewport_size({"width": 390, "height": 844})
            for route in ("vulnerable", "secure"):
                page.goto(f"{base}/{route}", wait_until="domcontentloaded")
                page.locator('body[data-rendered="true"]').wait_for()
                overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
                record(f"mobile_no_horizontal_overflow_{route}", not overflow, "390px viewport")

            record("no_uncaught_page_errors", not page_errors, f"errors={page_errors}")
            browser_version = browser.version
            browser.close()

        trace = {
            "evidence_type": "SCRIPTED CHROMIUM TEST — NOT AN LLM SUSCEPTIBILITY RESULT",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "browser": "Chromium",
            "browser_version": browser_version,
            "server": base,
            "all_values_synthetic": True,
            "real_llm_executed": False,
            "checks": checks,
            "result": "PASS",
        }
        (EVIDENCE / "browser_trace.json").write_text(json.dumps(trace, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[PASS] {len(checks)} browser and UI checks; evidence written to {EVIDENCE / 'browser_trace.json'}")
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    main()
