# Project status

The single-agent portfolio app is implemented locally. The terminal baseline remains available in chat.py. The main entry point is app.py. Offline demo mode uses a deterministic planner. Live mode supports Claude with local handbook search and OpenAI with embedding search.

Guided troubleshooting, searchable handbook articles and persistent case timelines are available from the browser in both chat modes.

## Verified

- Python 3.12.10 and SQLite 3.49.1 on Windows, using standard-library dependencies.
- Thirty-four offline tests cover the baseline chatbot, resolution memory and corrections, eligibility boundaries, approval, isolation, malformed requests, mocked model tool sequences, vector caching and the HTTP interface.
- The three multi-turn resolution conversations passed all seven checks offline, up from zero on the previous implementation at ff7063f. This measures the specified journeys; live model quality requires a credentialed evaluation.
- The expanded offline evaluation passed 35 scenarios. The top-ranked passage matched in 24/24 retrieval cases, the expected tool appeared in 35/35 cases, and 35/35 answers passed their factual-fragment checks.
- A separate real HTTP run verified session creation, the order list, refund preparation, explicit approval and persistence after reload in an isolated database.
- JavaScript passed Node's syntax check. The automated browser preview did not produce a rendered page for inspection, so visual verification remains open.

The live connection dialog and first chat turn passed HTTP-handler tests with simulated OpenAI responses, including rejected credentials and exhausted quota.

The Claude integration passed mocked HTTP tests for connection, tool use, local handbook retrieval and rejected credentials. A real Messages API connection attempt received HTTP 401. A successful credentialed Claude reply remains unverified.

Shopping tests exercise revised budgets, interrupted conversations, fit and runtime constraints, ordered comparisons and ambiguous follow-ups. Live tool and model-selection tests use simulated provider replies.

## Remaining validation

No OpenAI API key was configured during development. A real live turn, live semantic retrieval and live evaluation scores remain unverified. The first live check should include a handbook query and a refund follow-up. The browser interface and persistent memory are designed for a single demo customer on a local machine. Refunds and tickets are simulations. The optional multi-agent extension is deferred.
