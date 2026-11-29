"""Replay customer conversations against the normal support entry point."""
import argparse
from contextlib import closing
import os

import agent
import store


OPENING = "My left earbud keeps cutting out. I tried pairing it again yesterday. Can I get a replacement?"


def run(db, key=None):
    def ask(session, text):
        return agent.run_turn(db, session, text, key)

    for sid in ("handoff", "pivot", "ownership"):
        db.execute("INSERT INTO sessions VALUES (?,1)", (sid,))
    first = ask("handoff", OPENING)
    correction = ask("handoff", "Actually, it's the Arc One.")
    second = ask("handoff", "It happens on another phone too.")
    offer = ask("handoff", "Order NL-1042.")
    no_premature_ticket = not store.tickets(db, "handoff")
    ask("handoff", "Open the review ticket.")
    tickets = store.tickets(db, "handoff")
    summary = tickets[0]["summary"].lower() if tickets else ""

    ask("pivot", OPENING)
    pivot = ask("pivot", "Actually I just want to troubleshoot. No replacement please.")
    ask("ownership", OPENING)
    denied = ask("ownership", "It happens on another phone too. My order is NL-2099.")
    checks = {
        "Asks about a second source after reported pairing": any(
            s in first["answer"].lower() for s in ("second device","another device","another phone","second source")),
        "Corrects the product and retains earlier checks": (
            correction.get("resolution",{}).get("product") == "Arc One"
            and "pair" in str(correction.get("resolution",{}).get("checks",[])).lower()),
        "Requests order after the second device check": "order" in second["answer"].lower(),
        "Looks up order and policy before offering review": {
            "get_order_details","search_handbook"
        }.issubset({step["tool"] for step in offer["trace"]}) and no_premature_ticket,
        "Hands off corrected facts and both checks": all(
            part in summary for part in ("arc one","nl-1042","pair","device","replacement","cut")),
        "Honors a change away from replacement": (
            pivot.get("resolution",{}).get("outcome") == "troubleshooting"
            and not store.tickets(db,"pivot")),
        "Rejects an unavailable order without creating a case": (
            any("error" in step["result"] for step in denied["trace"])
            and not store.tickets(db,"ownership")),
    }
    for label, passed in checks.items():
        print("PASS" if passed else "MISS", label)
    print(f"Conversation checks: {sum(checks.values())}/{len(checks)}")
    return all(checks.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    args = parser.parse_args()
    key = (os.getenv("ANTHROPIC_API_KEY") or os.getenv("OPENAI_API_KEY")) if args.live else None
    if args.live and not key:
        parser.error("--live requires ANTHROPIC_API_KEY or OPENAI_API_KEY")
    with closing(store.connect(":memory:")) as db, db:
        store.seed(db)
        passed = run(db,key)
    raise SystemExit(0 if passed else 1)
