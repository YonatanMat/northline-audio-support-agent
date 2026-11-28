"""A single-turn customer support assistant for the terminal."""

import getpass
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


INSTRUCTIONS = (
    "You are a customer support assistant for Northline Audio, a fictional shop. "
    "Answer briefly in plain English. You can offer general troubleshooting. "
    "You have no company policies, order records, or tools. When a question "
    "requires them, explain what information is unavailable. Never invent a "
    "policy, promise a refund, or claim you performed an action. Ask for "
    "clarification when it helps. Do not request sensitive personal information."
)


def ask_model(question, api_key, model):
    payload = {
        "model": model,
        "instructions": INSTRUCTIONS,
        "input": question,
        "max_output_tokens": 400,
        "store": False,
    }
    request = Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=45) as response:
        result = json.load(response)

    if result.get("status") != "completed":
        raise ValueError("The model response was incomplete. Try a shorter question.")
    parts = []
    for item in result.get("output", []):
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text":
                    parts.append(part["text"])
                elif part.get("type") == "refusal":
                    parts.append(part["refusal"])
    answer = "\n".join(parts).strip()
    if not answer:
        raise ValueError("The model returned no displayable text.")
    return answer


def main():
    model = os.getenv("OPENAI_MODEL") or "gpt-4.1-mini"
    print(f"Northline Audio | {model} | Each question starts fresh. Type /quit to exit.")
    api_key = os.getenv("OPENAI_API_KEY") or getpass.getpass("OpenAI API key (hidden): ")
    if not api_key.strip():
        print("An API key is required for live chat.")
        return
    while True:
        question = input("You: ").strip()
        if question.lower() == "/quit":
            return
        if not question:
            continue
        try:
            print("Support:", ask_model(question, api_key.strip(), model))
        except HTTPError as error:
            hints = {401: "Check your API key.", 403: "Check project permissions.",
                     404: "Check model access.", 429: "Check API quota or try later."}
            print(f"API error {error.code}.", hints.get(error.code, "Check the request or try later."))
        except (URLError, TimeoutError):
            print("Could not reach OpenAI. Check your connection and try again.")
        except ValueError as error:
            print("Response error:", error)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
