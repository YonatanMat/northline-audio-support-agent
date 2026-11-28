# Learn the agent by tracing one refund

For the resolution workflow, follow one correction through resolution.update, agent.run_turn and the saved turn. The latest turn carries a structured snapshot, so short-term message history can roll over while the issue survives. In live mode the model sees this snapshot as customer-reported data, can save a quoted observation and selects its next tool. Python checks ownership and review consent. Compare the three journeys in evaluate_resolution.py to see how changing a single preference affects the next action.

Start in offline mode and type **“I want a refund.”** Reply **“NL-1042.”** Before approving, expand **Tools used**. Read the first call’s arguments and result. Which part came from the customer, and which came from the shop? Keep that question in mind as you trace the live version.

## 1. A language model receives messages

Read ask_model in chat.py. A large language model predicts successive pieces of text using the instructions and information in its input. The role prompt tells it how a Northline support representative should behave. Changing a sentence in that prompt and comparing replies is a prompt-engineering experiment. The small terminal program gives you the baseline from before the agent had tools.

## 2. Give it a source of truth

Open knowledge/handbook.md. RET-01 sets the refund window using the delivery date. A model can know what a refund usually means yet still guess the wrong rule for this shop. A straightforward first experiment is to include this paragraph in a model request. Including an entire growing handbook consumes input tokens and crowds the model’s limited context window.

## 3. Find a passage by meaning

Read chunks and search in knowledge.py. Each heading marks a chunk with its own citation ID, title and passage. Keeping a rule together with its exceptions helps retrieval preserve its meaning. In live mode an embedding model converts each passage and the question into numeric vectors. Cosine similarity measures how closely their directions align. SQLite stores document vectors by model and a hash of the text; the app compares them directly. Scanning the small handbook keeps the search code inspectable.

Try “Can I get my money back?” and “What is your return policy?” Compare their retrieved passages. Offline mode uses word overlap and a small synonym list. The live embedding model can match additional paraphrases. Both ranking methods can retrieve an irrelevant passage. The score cutoff and the wording of each chunk are choices to evaluate.

## 4. Generate an answer using what was retrieved

In agent.py, search_handbook returns passages to the model. The model can then use them when writing its answer. This is retrieval-augmented generation (RAG). Citations let you inspect its evidence. The app checks that cited IDs came from this turn and exposes the actual source text. A valid ID can still accompany a mistaken interpretation. Compare the answer with the passage yourself.

## 5. Give each conversation memory

Read history in store.py and the beginning of run_turn in agent.py. SQLite saves successful turns with their answers and tool traces. The browser holds an opaque session cookie. On the next visit the server uses it to retrieve the conversation. The model receives the latest eight question-and-answer pairs so that input size stays bounded. The UI displays up to forty turns. A previous message can explain what “that order” refers to; a fresh lookup supplies its current state.

## 6. Let the model ask a program a question

Look at SCHEMAS, execute and store.eligibility. Each schema gives a function name, its purpose and an argument shape. For example, check_refund_eligibility accepts an order_id string. A function call is structured output the program can validate and execute. Python joins the order to the current customer's session and compares the delivery date with the 30-day rule. The server supplies the identity. Changing a customer ID in a chat message cannot change that join.

## 7. Follow one decision loop

In live mode, run_turn sends the question and tool definitions to OpenAI. A model response can contain a final message or a tool call. After a call, Python sends its result back with the matching call ID. The model can then finish, ask a question or call another tool. For a refund it might inspect an order before checking the policy. For a warranty definition it might need only one search. The program allows up to five calls and six model responses per turn.

Compare the visible traces for a warranty question and a refund. These show observable actions and evidence. The offline demo runs a hand-written selection of familiar paths, so use live mode when studying model-selected decisions.

## 8. Separate a suggestion from an authorized action

Preparing a request writes a pending record. Submitting it requires clicking the browser approval button. The approval endpoint rechecks the session, eligibility and pending request. The model’s tool list contains no submission function. The database allows one refund request per order. Repeating a successful approval returns its existing status.

Run evaluate.py to measure retrieval, tool selection and factual fragments. Then read tests/test_agent.py for the 30-day boundary, unsupported citations, bounded execution and injected instructions. The injection test forces an unsafe tool selection from a simulated model and checks that the application rejects it. Live resistance to persuasive prompts and answer quality require separate model evaluation.

## 9. Demonstrate the result

Use one eligible refund, one in-transit order and one handbook question. Show the evidence, reload the page, and show that approval persists. For a portfolio discussion, explain which components remain trustworthy even if the model gives a poor answer. The strongest example in this project is the separate approval path.

The optional multi-agent stage is a future experiment. The current loop makes it possible to measure a single agent first and compare any more complex design against it.
