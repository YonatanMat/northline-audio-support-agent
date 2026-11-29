# Northline Audio Support Desk

A local portfolio app for a fictional audio shop. Ask about a policy, troubleshoot a product, check stock, track an order or prepare a refund. The browser shows the answer, supporting passages and the tool calls behind it. An explicit button submits an eligible refund request into the simulated order system.

## Run on Windows

On the configured Windows desktop, double-click **Northline Support Desk** to start the offline demo in your default browser. Double-click it again to reopen the running desk. To stop it, restore its minimized console and press Ctrl+C.

Open PowerShell in this folder. On a fresh checkout with Python 3.12 installed, create the environment once with `python -m venv --without-pip .venv`. All runtime and test dependencies ship with Python. This checkout already has the environment.

```powershell
.\.venv\Scripts\python.exe app.py
```

Open **http://127.0.0.1:8765**. Offline demo mode uses local rules and handbook search. It works without an API account and covers the example journeys below. Stop the server with Ctrl+C.

To run the **model-driven agent**, start it with the following command. It reads ANTHROPIC_API_KEY first, then OPENAI_API_KEY, or prompts privately. Requests use your API quota. The selected conversation context, tool outputs and handbook excerpts may be sent to the selected provider. Use fictional data.

```powershell
.\.venv\Scripts\python.exe app.py --live
```

For Anthropic keys, the app uses Claude Haiku 4.5 via the Messages API, with local handbook retrieval and the same support tools. Set ANTHROPIC_MODEL to override the default. Only the selected provider receives the chat. For OpenAI keys, the default model is gpt-4.1-mini. OPENAI_MODEL can select another Responses API model supporting these function schemas. Semantic retrieval uses text-embedding-3-small. On first search the app embeds each handbook section and caches the vectors in SQLite. Later queries embed the question and any changed sections. [Function calling](https://developers.openai.com/api/docs/guides/function-calling/) · [Embeddings](https://developers.openai.com/api/docs/guides/embeddings/)

The browser also offers live mode from the **Offline demo** menu above the conversation. Choose **Use live chat** with one fresh Anthropic Console or OpenAI API key, or an existing server environment key. Switching back to offline clears an entered key from server memory.

## Try a complete support case

For a conversation that crosses troubleshooting and warranty review, select **Resolve an issue**. Try these messages in order.

1. “My left earbud keeps cutting out. I tried pairing it again yesterday. Can I get a replacement?”
2. “Actually, it's the Arc One.”
3. “It happens on another phone too.”
4. “Order NL-1042.”

Expand **Current issue summary** to inspect the corrected product, reported checks and preferred outcome. The agent checks the matching order and warranty passage before offering review. Choose **Open the review ticket** to save the handoff in **My cases**. You can also change direction with “Actually I just want to troubleshoot. No replacement please.” **End this issue** clears the active summary; historical turns and tickets remain available.

Run `python evaluate_resolution.py` for the multi-turn benchmark. It includes a product correction, a change of outcome and an unavailable order. Use `--live` with your API key to run the same conversations against the model.

Open **Guided troubleshooting**, choose **Music cutting out**, and try the first check. Select **Still happening** to continue or **That fixed it** to finish. If all checks fail, select **Open a case with these checks**. The case carries the symptoms and completed checks into a local support ticket.

Open **My cases** to add a follow-up, mark the issue resolved or reopen it. Ask “Show the history for TK-0001” using your actual case number to read the timeline in chat. **Browse handbook** searches the full text of all 31 topics without an API key. For a quick comparison, search “gift” to find advice for choosing a present and policies for a gift recipient.

After entering a key, press Enter or choose **Use live chat**. Wait for the connection check and send a question when the connected model name appears. If the check fails, the dialog shows the reason. After updating the app, close the running server console before reopening the shortcut.

## Product conversations

Try “I need earbuds for an eight-hour flight under $100,” then “Actually, make it under $25.” The shopper remembers the category and listening time, checks stock and explains the compromises if nothing fits. Ask “Compare the P20i and AirPods. How much extra would the Apple pair cost?” and refer to “the second one” in the next question. Use “Reset my preferences” to start fresh.

In live mode Claude and OpenAI can translate free-form preferences into a structured catalog search. The app calculates the shortlist and gives the model the evidence to explain it. With an Anthropic key you can also select **Sonnet 5.5** in the chat mode dialog for more demanding conversations. This is an opt-in API cost increase over the standard Haiku 4.5 setup. Model access depends on your account. [Anthropic model details](https://platform.claude.com/docs/en/models/sonnet-5-5/overview)

The ordered catalog includes standard Apple AirPods 4, soundcore P20i, and three fictional Northline products used by the sample orders. Both live providers and the offline demo can read the same catalog. Manufacturer pages support the real specifications; shop USD prices and inventory are simulated. Finish options describe the model and do not imply stock in every color.

Try “Compare AirPods and P20i for battery life” followed by “Which one lasts longer on a single charge?” Try “What colour are Loop Buds?” or ask for every product in catalog order and then in reverse. Expand a product citation to inspect its specifications and open the manufacturer page.

## Demo walkthrough

| Try this | What to inspect |
| --- | --- |
| “I want a refund.” Then “NL-1042.” | The first reply asks for the missing order ID. The tool results then show the order, eligibility and prepared request. Click **Approve simulated submission** and reload to see the durable status. |
| “What can I buy for $90?” | Compare matching models, including current availability. |
| “People can't hear me on calls.” Then “I already tried that.” | Follow microphone troubleshooting into a specialist review. |
| “Show my orders” or “Show my tickets.” | Inspect account orders or this conversation’s tickets. |
| “Track NL-1043.” | This order is in transit. Asking for a refund before delivery exercises a different branch. |
| “Is NL-1044 eligible for a refund?” | The order is older than 30 days. Look for the policy reference and an explanation. |
| “What does the warranty cover?” | Expand the cited handbook section and inspect the search results. |
| “Is Field Mini in stock?” | The availability tool reads inventory from SQLite. |
| “Please open a human support ticket.” | The ticket tool returns a local reference. No external support service is connected. |

Fresh fixtures set NL-1042's delivery to 14 days ago. Eligibility changes as time passes. To give a presentation with fresh fixtures without disturbing any existing conversation, start with a new database filename and port, e.g. `python app.py --database data/presentation-01.sqlite3 --port 8766`. The browser cookie resumes its conversation for 30 days when the same database and hostname are used. Each new browser profile plays the same fictional customer; this is a local single-customer demo.

## Architecture

```mermaid
flowchart LR
  UI[Browser] --> Web[Python HTTP handler]
  Web --> Agent[Support turn]
  Agent --> Planner[Model or offline demo]
  Planner -->|tool request| Tools[Validated Python tools]
  Tools --> DB[(SQLite)]
  Tools --> KB[Handbook search]
  KB --> DB
  Tools -->|observed result| Planner
  Planner -->|answer and evidence| UI
  UI -->|approval click| Approval[Recheck owner and policy]
  Approval --> DB
```

## Follow the implementation

| File | Start here to understand |
| --- | --- |
| chat.py | The original Stage 1 terminal assistant and a single API request. |
| knowledge/handbook.md and knowledge.py | Company facts, section-sized chunks, embedding storage, cosine similarity and the offline search baseline. |
| agent.py and demo.py | Shared tools, live model execution and the offline conversational planner. |
| store.py | Fictional customers, products, orders, refund eligibility, approval and durable history. |
| app.py and web/ | The local HTTP boundary and browser UI. The server owns credentials and selects the customer from the session. |
| evaluate.py and tests/ | Repeatable evaluation cases, behavioral tests, and API-contract tests. |
| LEARNING.md | A guided reading order with small experiments. |
| STATUS.md and HANDOFF.md | Verification results, current limitations and how to resume work. |

## Verify

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe evaluate.py
```

The evaluation reports top-ranked document matches, tool selection and simple answer checks. For the same scenarios using the actual model, set ANTHROPIC_API_KEY or OPENAI_API_KEY in your environment and run `python evaluate.py --live`. It creates an isolated in-memory database. Live scores can vary, and text-fragment checks can miss mistakes or reject valid paraphrases. Read actual tool traces alongside the scores.

The server binds to loopback. The project uses synthetic data, a demo identity and simulated actions. The optional multi-agent extension is future work.
