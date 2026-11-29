"""Anthropic Messages API transport and client-side tool calls."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SONNET = "claude-sonnet-5-5"


def is_claude(key):
    return bool(key and key.startswith("sk-ant-"))


def model():
    return os.getenv("ANTHROPIC_MODEL") or "claude-haiku-4-5"


def message(key, messages, instructions, schemas, max_tokens=900, model_id=None):
    payload = {"model":model_id or model(), "max_tokens":max_tokens, "messages":messages}
    if instructions:
        payload["system"] = instructions
    if schemas:
        payload["tools"] = [{"name":s["name"], "description":s["description"],
                             "input_schema":s["parameters"]} for s in schemas]
    request = Request("https://api.anthropic.com/v1/messages", json.dumps(payload).encode(),
                      {"x-api-key":key, "anthropic-version":"2023-06-01","Content-Type":"application/json"})
    try:
        with urlopen(request,timeout=35) as response:
            reply = json.load(response)
    except HTTPError as exc:
        hints = {400:"Check your API credit balance and configured model.",
                 401:"The API key was rejected. Use a fresh Anthropic Console API key.",
                 402:"Check your Anthropic Console credit balance.",
                 403:"This key lacks access to the requested operation.",
                 404:"Check ANTHROPIC_MODEL and model access in your Console.",
                 429:"The rate limit was reached. Wait briefly and retry."}
        raise RuntimeError(f"Anthropic HTTP {exc.code}. " + hints.get(exc.code,"Try again shortly.")) from None
    except (URLError, TimeoutError):
        raise RuntimeError("Anthropic could not be reached. Check the connection and retry.") from None
    if reply.get("stop_reason") not in ("end_turn","tool_use","stop_sequence","refusal"):
        raise RuntimeError("Claude did not complete the reply. Try a shorter request.")
    return reply
