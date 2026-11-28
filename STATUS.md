# Project status

The single-agent portfolio app is implemented locally. The terminal baseline remains available in chat.py. The main entry point is app.py. Offline demo mode uses a deterministic planner. Live mode enables OpenAI tool selection and embeddings with --live.

## Verified

- Python 3.12.10 and SQLite 3.49.1 on Windows, using standard-library dependencies.
- Eighteen offline tests cover the baseline chatbot, memory, eligibility boundaries, approval, isolation, malformed requests, mocked model tool sequences, vector caching and the HTTP interface.
- The expanded offline evaluation passed 27 scenarios. The top-ranked passage matched in 19/19 retrieval cases, the expected tool appeared in 27/27 cases, and 27/27 answers passed their factual-fragment checks.
- A separate real HTTP run verified session creation, the order list, refund preparation, explicit approval and persistence after reload in an isolated database.
- JavaScript passed Node's syntax check. The automated browser preview did not produce a rendered page for inspection, so visual verification remains open.

## Remaining validation

No OpenAI API key was configured during development. A real live turn, live semantic retrieval and live evaluation scores remain unverified. The first live check should include a handbook query and a refund follow-up. The browser interface and persistent memory are designed for a single demo customer on a local machine. Refunds and tickets are simulations. The optional multi-agent extension is deferred.
