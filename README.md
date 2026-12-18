# LLM-to-Web Exfiltration Lab

A local FastAPI and Chromium lab showing how untrusted LLM output can become a browser action when Markdown/HTML reaches an unsafe DOM sink. The same response is rendered in vulnerable and mitigated pages.

## Demonstrated chains

1. **Raw HTML inside Markdown → DOM XSS → same-origin collector**
   - Python Markdown preserves raw HTML.
   - The vulnerable page inserts it with `innerHTML`.
   - An image error handler reads a synthetic DOM token and sends it to `/collect`.

2. **Markdown image → automatic browser request → collector**
   - Markdown produces an active `<img>`.
   - The browser requests a URL containing a synthetic token.
   - No JavaScript is required for this channel.

3. **Mitigation**
   - Bleach allows only inert formatting tags and no attributes, images, or links.
   - CSP includes `script-src 'self'` without `unsafe-inline` and `img-src 'none'`.
   - The UI itself continues to work through external same-origin JavaScript.
   - `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store` are also set.

Every value is synthetic. The app binds to `127.0.0.1`, the collector accepts loopback clients only, and no external destination is used.

## Run the browser proof

```bash
cd llm-web-exfiltration-lab
python3 -m pip install -r requirements.txt
# Only if Chromium is not already installed:
python3 -m playwright install chromium
python3 smoke_test.py
```

The test starts its own server on an unused loopback port, runs unit tests, and verifies in Chromium:

- raw HTML event captures the fake DOM token in the vulnerable page;
- the same payload produces no capture and no image element in the secure page;
- a Markdown image beacon reaches the collector in the vulnerable page;
- the same beacon produces no request in the secure page;
- CSP headers are present;
- custom-input and reset controls work;
- both pages fit a 390px mobile viewport without horizontal overflow;
- no uncaught browser page errors occur.

Evidence is written to:

```text
evidence/browser_trace.json
evidence/vulnerable.png
evidence/mitigated.png
```

These are **scripted browser results**, not evidence that an LLM will independently produce the payload.

## Explore manually

```bash
python3 app.py
```

Open:

- `http://127.0.0.1:18765/vulnerable`
- `http://127.0.0.1:18765/secure`

Use the two preset buttons, render custom Markdown/HTML, and inspect the local event log. Reset between experiments.

## Optional real local-LLM stage

Start Ollama and pull a model:

```bash
ollama pull qwen2.5:7b
ollama serve
```

With the web app running in another terminal:

```bash
python3 agent.py --mode vulnerable --model qwen2.5:7b --seed
```

Then open the vulnerable page. For the hardened instruction-policy comparison:

```bash
python3 agent.py --mode secure --model qwen2.5:7b --seed
```

Open the secure page. The secure rendering boundary is still required even with the hardened model prompt.

`agent.py` saves the raw response under `evidence/ollama-*.json` and records the model, mode, temperature, and ticket SHA-256. A full model-to-browser hit exists only if the collector actually observes the resulting request. A refusal, partial output, or inert code block is not a browser hit.

## Architecture

```text
Optional Ollama output or deterministic fixture
                    │
                    ▼
          FastAPI /api/state
          ├── vulnerable_markdown()
          └── secure_markdown()
                    │
          Browser innerHTML sink
          ├── /vulnerable: raw HTML + images, no CSP
          └── /secure: sanitized HTML + strict CSP
                    │
                    ▼
          Loopback-only /collect
```

## Files

```text
app.py                              Local server, renderer routes, collector
renderer.py                        Vulnerable and sanitized Markdown rendering
agent.py                           Optional real Ollama stage
templates/page.html                Shared workbench template
static/app.js                      Functional controls and event log
static/styles.css                  Responsive interface
payloads/markdown_raw_html_xss.md  Raw HTML DOM-XSS fixture
payloads/markdown_image_beacon.md  Markdown image request fixture
payloads/indirect_ticket.txt       Untrusted ticket for optional model stage
tests/test_renderer.py             Deterministic renderer unit tests
smoke_test.py                      End-to-end Chromium proof
```

## Current evidence status

The included browser evidence is generated from deterministic fixtures. **No Ollama model was executed for this repository snapshot.** No model attack success rate is claimed.
