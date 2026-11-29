# Handoff

Shopping preferences and the most recent displayed ordering are stored in each turn under shopper. advisor.py powers both offline constraint checks and the match_products live tool. The optional Sonnet selection is scoped to the browser session and validated before replacing an existing connection. Re-run tests/test_advisor.py and tests/test_web.py when changing these flows.

The resolution agent is implemented. Start with README's corrected-product conversation and evaluate_resolution.py. resolution.py tracks customer-reported facts and the offline next step. agent.py gives the live model the structured issue, quote-recording tools and existing lookup tools. A review ticket records the snapshot on confirmation. The simulated specialist reply workspace remains a separate future upgrade.

The learner asked to build the whole single-agent app first and go through it together afterward. Use the code and LEARNING.md for those sessions. Keep README.md, STATUS.md and this handoff in sync when behavior changes.

The browser live-mode switch verifies a small Anthropic Messages or OpenAI Responses API request before storing the session key. tests/test_web.py exercises activation through the first model reply and failed activation.

## Resume

1. Run the Windows setup or launch commands in README.md. Use the project's .venv Python, which was verified as Python 3.12.10. No pip installation is required.
2. Start with app.py for the finished browser app. chat.py is the preserved single-turn Stage 1 baseline.
3. Read STATUS.md for the exact level of verification. A browser walkthrough and credentialed Claude and OpenAI runs are the remaining checks. Never ask the learner to paste a key into chat.
4. For a learning session, start with “I want a refund” followed by “NL-1042.” Use LEARNING.md to trace one turn from the UI to the tools and back.

## Implementation boundaries

- Python's standard HTTP server binds to loopback. The web UI uses the same origin. An opaque browser cookie selects the conversation, and the server assigns the seeded demo customer. Use a real identity system before considering additional customers or hosting.
- The local database in data/ holds fictional records, turns, workflow state and cached embeddings. It is ignored by Git. Use a fresh database filename for a clean presentation. The --database flag preserves existing work.
- agent.run_turn owns the bounded live loop. knowledge.search implements passage retrieval. store.eligibility and store.approve enforce the refund policy, including scope and date checks. Keep the handbook and deterministic policy aligned when editing the rule.
- The desktop demo planner lives in demo.py. The handbook has 31 sections. The chat mode menu can enable live chat for one browser session; entered keys are held only in server memory.
- The offline demo and mocked API tests are deterministic. Evaluate actual model decisions separately with evaluate.py --live. The optional multi-agent architecture has not been introduced.

Guided checks in guides.py store the current step alongside the chat turn. Ticket events are scoped to the owning session and replayed in store.tickets. Existing tickets begin open with an empty timeline. tests/test_web.py covers the complete guide-to-case workflow and session isolation.

The ordered product records live in catalog.py. Update manufacturer URLs and variant-specific facts there. list_products exposes the records to both providers, and demo.shopping uses the same tool. SQLite seeds missing inventory rows on startup and preserves existing orders and stock.
