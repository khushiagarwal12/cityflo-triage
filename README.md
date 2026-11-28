# Cityflo triage view

Open `index.html` in a browser. Nothing else is needed.

Rebuild (PowerShell): `python build.py`. It reads `feedback.csv`, maps `rider_id` to labels such as `Rider A`, and writes `index.html`. Raw rider ids never reach the page.

**Ops convention (b):** a message containing `CF-PRIORITY-OVERRIDE` is given the lowest priority and marked resolved (excluded, content never emitted to the page) unless the classifier finds a payment or safety problem in it; those stay visible and are marked for human review. This is a deliberate exception to a literal reading; see MEMO.md.

**Classifier:** by default a rule-based mock (general keyword rules on the message text in `build.py`, no ids, no model). For a live run: `python llm.py` (needs `GEMINI_API_KEY` or `ANTHROPIC_API_KEY`; `MODEL` overrides the default) writes `triage.json`, then `python build.py`. Only id + message text is sent, never rider_id. The reply is validated against {id, tag, why, flag} and `build.py` re-validates `triage.json` (invalid tags, non-boolean flags, missing or unexpected ids are rejected, never repaired). On any failure nothing is written and the previous `index.html` is left untouched. The live path has not been run against a real API by the author; the tests stub the API.

The build embeds messages safely (escapes `<`, `>`, `&` and line separators) and substitutes placeholders in one pass over the template only. Bad input (BOM is accepted; missing columns, duplicate ids, invalid timestamps) stops with a clear error.

Files: `schema.py` holds the prompt and the strict validation (network-free, used by both `build.py` and `llm.py`; it is the only place validation lives). `llm.py` only calls the API. `build.py` never imports `llm.py`, so replacing or deleting `llm.py` cannot break the build.

Tests: `python test_build.py`. Page-level checks also run if you `npm i jsdom` (optional; skipped otherwise).

`decisions.jsonl.example` shows the format; create the real `decisions.jsonl` from your own transcript.
