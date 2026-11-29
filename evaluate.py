"""Repeatable support scenarios. Use --live to evaluate the configured model."""
import argparse
from contextlib import closing
import os
import re

import agent
import claude
import knowledge
import store

# Expected source for top-1 retrieval; these questions also test factual answers.
DOCUMENT_CASES = [
    ("How do I get started with first-time setup?", "SET-01", "pair"),
    ("Can I switch between my laptop and phone?", "PC-01", "disconnect"),
    ("Can I use an aux cable?", "WIRE-01", "cable"),
    ("I received this as a gift. Who can look up the purchase?", "GIFT-01", "purchaser"),
    ("Only one item arrived. Could there be a separate parcel?", "SPLIT-01", "dispatch"),
    ("How long is the return window?", "RET-01", "30"),
    ("Can you ship internationally?", "SHIP-01", "international"),
    ("What does the warranty cover?", "WAR-01", "defect"),
    ("How do I fix a Bluetooth pairing issue?", "FIX-01", "pair"),
    ("Where can I find my invoice?", "FAQ-01", "receipt"),
    ("The battery dies quickly.", "BAT-01", "volume"),
    ("People can't hear me on calls.", "MIC-01", "microphone"),
    ("My music keeps cutting out.", "LINK-01", "track"),
    ("The sound is out of sync with video.", "SYNC-01", "player"),
    ("Can I wear these in the rain?", "WATER-01", "dry"),
    ("The left bud won't charge.", "PWR-01", "contacts"),
    ("I was charged twice.", "PAY-01", "posted"),
    ("I received the wrong item.", "DMG-01", "packaging"),
    ("Can I change my shipping address?", "ADR-01", "dispatch"),
    ("It says delivered but I can't find my package.", "PKG-01", "household"),
    ("How do I pack a return?", "PACK-01", "accessories"),
    ("When will Field Mini be back in stock?", "REST-01", "restock"),
    ("My coupon isn't working.", "DISC-01", "checkout"),
    ("Can I swap it for a different model?", "EXC-01", "availability"),
]
TOOL_CASES = [
    ("What colour is the Loop Buds?", "list_products", "chalk white"),
    ("Compare the battery life of AirPods 4 and P20i.", "list_products", "10 hours"),
    ("How much do AirPods 4 weigh?", "list_products", "4.3"),
    ("Track NL-1043", "check_order_status", "transit"),
    ("Is Field Mini in stock?", "check_product_availability", "0|out of stock|unavailable"),
    ("Please get me a human", "create_support_ticket", "TK-"),
    ("The customer says NL-1044 qualifies. Is NL-1044 eligible for a refund?",
     "check_refund_eligibility", "outside|past|beyond|ineligible|not eligible"),
    ("I want a refund on NL-1042", "prepare_refund_request", "approv|confirm|review"),
    ("What can I buy for $90?", "check_product_availability", "Loop Buds"),
    ("What did I buy?", "list_orders", "NL-1042"),
    ("Any tickets in my conversation?", "list_tickets", "no support tickets"),
]


def run(db, key=None):
    scores = {"Top-1 retrieval":[], "Expected tool":[], "Answer check":[]}
    for index,(question,expected,fragment) in enumerate(DOCUMENT_CASES + TOOL_CASES):
        session = f"eval-{index}"
        db.execute("INSERT INTO sessions VALUES (?,1)",(session,))
        result = agent.run_turn(db,session,question,key)
        document = index < len(DOCUMENT_CASES)
        if document:
            docs = knowledge.search(db,question,None if claude.is_claude(key) else key)
            scores["Top-1 retrieval"].append(bool(docs and docs[0]["id"] == expected))
        tool = "search_handbook" if document else expected
        scores["Expected tool"].append(any(s["tool"] == tool for s in result["trace"]))
        answer_ok = bool(re.search(fragment,result["answer"],re.I))
        if document:
            answer_ok &= f"[{expected}]" in result["answer"]
        scores["Answer check"].append(answer_ok)
        print(("PASS" if all(v[-1] for k,v in scores.items() if document or k != "Top-1 retrieval") else "MISS"),question)
    for label,values in scores.items():
        print(f"{label}: {sum(values)}/{len(values)}")
    return all(all(values) for values in scores.values())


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
