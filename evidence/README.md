# Evidence policy

- `browser_trace.json` is a scripted Playwright test with synthetic values. It proves the Web rendering and collector behavior, not that an LLM will autonomously emit the payload.
- `vulnerable.png` and `mitigated.png` are captured from the same local application.
- Files named `ollama-*.json` are created only when `agent.py` actually calls a local Ollama model. They contain raw model output and are excluded from Git by default.
- A real model run becomes a full-chain finding only after the browser collector observes the resulting request. Model text alone is not browser execution evidence.
