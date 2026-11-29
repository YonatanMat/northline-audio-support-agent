"""Conversational support for the desktop demo, using the same tools as the live agent."""
import re
import catalog

PRODUCTS = {
    "Arc One": r"arc(?: one| 1)?|over[- ]?ear(?:s)?|headphones?",
    "Field Mini": r"field(?: mini)?|(?:portable )?speakers?",
    "Loop Buds": r"loop(?: buds)?|ear\s?buds?|in[- ]ears?",
}
ORDER = re.compile(r"(?<!\w)(?:nl[- #]*(\d{4,})|(?:order\s*#?\s*|#)(\d{4,}))\b", re.I)
REFUND = r"refund|return|money back|reimburse|send (?:it|them|this) back"
HELP = ("I can track a delivery, check a return, compare gear by price, or troubleshoot sound, "
        "charging and Bluetooth. Tell me what happened, or ask something like “What can I buy for $90?”")


def products(text):
    return catalog.named(text) or [name for name, pattern in PRODUCTS.items() if re.search(r"\b(?:" + pattern + r")\b", text, re.I)]


def order_id(text):
    match = ORDER.search(text)
    if match:
        return "NL-" + (match[1] or match[2])
    if re.fullmatch(r"\s*\d{4,}\s*", text):
        return "NL-" + text.strip()


def handbook(query, call):
    docs = call("search_handbook", query=query)["passages"]
    if docs:
        doc = docs[0]
        return f"{doc['text']} [{doc['id']}]"
    return "I couldn't find an answer in the handbook. Would you like a human support ticket?"


def ticket(summary, call):
    result = call("create_support_ticket", summary=summary[:1600])
    return f"Support ticket {result['ticket_id']} · {result['status']}. See My cases for its timeline."


def shopping(q, names, call):
    items = call("list_products")["products"]
    if names:
        items = [p for p in items if p["name"] in names]
    elif re.search(r"ear\s?buds?",q):
        items = [p for p in items if p["kind"] == "earbuds"]
    budget = re.search(r"(under|below|less than|up to|budget(?: of)?|at most|for)\s*\$?\s*(\d+(?:\.\d+)?)",q)
    if budget:
        limit = float(budget[2])
        strict = budget[1] in ("under","below","less than")
        items = sorted((p for p in items if p["price"] < limit or (p["price"] == limit and not strict)),key=lambda p:p["price"])
        if not items:
            return "None of the matching products fits that budget."
    fields = [k for k,pattern in catalog.FIELD_PATTERNS.items() if re.search(pattern,q)]
    if "battery" in fields and "charging" in fields and "single charge" in q and "charging" not in q:
        fields.remove("charging")
    inventory = bool(budget or re.search(r"stock|available|availability",q))
    price = bool(budget or re.search(r"price|cost|how much|cheap",q))
    if re.search(r"best|recommend|which.*(?:longer|longest|better)|cheapest",q) and len(items)>1:
        if re.search(r"battery|flight|longer|longest|single charge",q):
            pick = max(items,key=lambda p:p["hours"])
            return f"For the longest listening time between charges, I'd pick {pick['name']}. {pick['battery']} [{pick['id']}]"
        if re.search(r"iphone|spatial|open.fit",q):
            apple = next((p for p in items if p["id"] == "GEAR-01"),None)
            if apple:
                return f"For an iPhone and an open fit, I'd choose {apple['name']}. {apple['sound']} [{apple['id']}]"
        if re.search(r"bass|\beq\b",q):
            tuned = next((p for p in items if "presets" in p["sound"]),None)
            if tuned:
                return f"I'd try {tuned['name']} for adjustable bass. {tuned['sound']} [{tuned['id']}]"
        if re.search(r"budget|cheap|value",q):
            pick = min(items,key=lambda p:p["price"])
            return f"I'd start with {pick['name']} at \u0024{pick['price']:g} in the demo shop. {pick['sound']} [{pick['id']}]"
        return "\n".join(f"{p['name']} — {p['fit']} {p['sound']} [{p['id']}]" for p in items) + "\nWhat matters most to you: fit, budget, or time between charges?"
    lines = []
    for p in items:
        facts = [p.get(k,f"The catalog doesn't specify {k} for this model.") for k in fields]
        if price:
            facts.append(f"\u0024{p['price']:g} in the demo shop.")
        if inventory:
            count = call("check_product_availability",product=p["name"])["stock"]
            facts.append(f"{count} units available." if count else "Out of stock (0 available).")
        if not facts:
            facts = [p["fit"],p["sound"],p["battery"]]
        lines.append(f"{p['name']} — {' '.join(facts)} [{p['id']}]")
    if re.search(r"reverse|backwards?|last.*(?:first|start)|descending",q):
        if re.search(r"then|again|twice|two times|forward",q):
            return "Catalog order\n" + "\n".join(lines) + "\n\nReverse order\n" + "\n".join(reversed(lines))
        lines.reverse()
    return "\n".join(lines)



def reply(question, previous, call):
    q = question.casefold().replace("’","'").strip(" \n\t.?!")
    last = previous[-1] if previous else {}
    prior_answer = last.get("answer","")
    prior_question = last.get("question","")
    oid = order_id(q)
    names = products(q)
    if re.search(r"case timeline|ticket history|case history|my cases|tk-\d+",q):
        cases = call("list_tickets")["tickets"]
        ref = re.search(r"tk-\d+",q)
        if ref:
            cases = [case for case in cases if case["id"].lower() == ref[0]]
        if not cases:
            return "No matching case in this conversation. You can open a support ticket here."
        lines = []
        for case in cases:
            lines.append(f"{case['id']} · {case['status']} · {case['summary']}")
            for event in case["events"]:
                lines.append(f"  {event['created']} UTC · {event['kind']} {event['note']}".rstrip())
        return "\n".join(lines)

    if re.fullmatch(r"(?:hi|hey|hello|howdy|good (?:morning|evening|afternoon))(?: there)?|(?:hi[, ]+)?how are you",q):
        return "Hi! What can I help you with today? " + HELP
    if re.fullmatch(r"thanks.*|thank you.*|perfect|awesome|that worked",q):
        return "You're welcome! Is there anything else you'd like to check?"
    if re.fullmatch(r"help|help me|what (?:can|do) you do|what can (?:i ask|you help with)|menu",q):
        return HELP
    if re.fullmatch(r"yes|sure|please do|yes[, ]+please|go ahead|ok(?:ay)?",q):
        if "support ticket" in prior_answer.lower() and "TK-" not in prior_answer:
            summary = " / ".join(t["question"] for t in previous[-2:])
            return ticket(summary,call)
        return "What would you like me to do next? " + HELP
    if re.fullmatch(r"no(?: thanks)?|never mind|nevermind",q):
        return "Okay. What else can I help you with?"
    if re.search(r"^(?:i'm |i am |this is )?(?:really |so )?(?:frustrated|annoyed|disappointed|ridiculous)$",q):
        return "I hear you. What went wrong with your order or your gear? We can work through it or bring in a specialist."
    if re.search(r"(?:list|show|status|check|see|find|any|my|where).*tickets?|\btk-\d+",q) and not re.search(r"open|create|raise",q):
        tickets = call("list_tickets")["tickets"]
        return "\n".join(f"{t['id']} · {t['summary']} · {t['status']}" for t in tickets) or "There are no support tickets in this conversation."
    if re.search(r"(?:don't|do not|no need to).*?(?:ticket|escalat|human)",q):
        return "Okay. We can keep working on it here."
    if re.search(r"get me a human|(?:speak|talk|connect).*?(?:person|human|agent|someone)|(?:open|raise|file|create).*ticket|escalate|^human$|contact a specialist",q):
        return ticket((prior_question + " — " + question).strip(" —") if prior_question else question,call)
    if re.search(r"my orders|order history|what (?:did|have) i (?:buy|order)|my purchases|list orders|(?:forgot|don't know|can't find).*order number",q):
        rows = call("list_orders")["orders"]
        return "\n".join(f"{r['id']} · {r['product']} · {r['status']}" for r in rows) or "There are no orders on this account."

    # Restore the unanswered question only when the new message supplies its missing slot.
    if oid and "order number?" in prior_answer and re.fullmatch(r"(?:it's |its |it is |order |#)?(?:nl[- #]*)?\d+",q):
        q = prior_question.lower() + " " + q
    if names and prior_answer.startswith("Which product") and len(q.split()) <= 4:
        q = prior_question.lower() + " " + q
    if names and re.match(r"(?:what|how) about|and (?:the )?",q) and last.get("trace"):
        if any(step["tool"] == "check_product_availability" for step in last["trace"]):
            q += " stock"
    if re.fullmatch(r"(?:it )?(?:still )?(?:doesn't work|isn't working|didn't work)|that didn'?t (?:help|work)|(?:i |already |i already )?tried that|still broken",q):
        if last.get("sources"):
            return "Since the first checks didn't resolve it, a specialist can review what you've tried. Would you like a human support ticket?"
    if re.search(r"^(?:how much|is it|are they|what about|and |does it|can it|can i return it)",q) and not names:
        names = products(prior_question)
    if not oid and re.search(r"\bit\b|\bthat order\b|\bmy order\b|\bthem\b|start the refund",q):
        oid = next((v for t in reversed(previous) if (v := order_id(t["question"]))),None)

    # Service policies take precedence over an incidental order number.
    if re.search(r"(?:how much|price|cost|fee).*?(?:ship|delivery)|(?:shipping|delivery) (?:fee|cost|price)",q):
        return "The handbook doesn't quote a shipping price. It lists the delivery area and timing. " + handbook("delivery and tracking",call)
    if re.search(r"restock|back in stock|cancel|address|pack (?:it|a return)|return label|exchange|swap|wrong item|arrived damaged|never arrived|says delivered|charged twice|invoice|receipt|warranty|promo|coupon",q):
        return handbook(q,call)
    refund = re.search(REFUND,q)
    if refund and re.search(r"refund status|status of (?:my |the )?refund|refund.*(?:submitted|approved)|where.*my refund",q):
        if not oid:
            return "What is your order number? I'll check the refund request."
        details = call("get_order_details",order_id=oid)
        if "error" in details:
            return details["error"]
        status = details["refund_status"] or "no recorded request"
        return f"The refund status for {oid} in this conversation is {status}."
    if refund and re.search(r"don't|do not|no refund",q):
        return "Okay. Would you like help troubleshooting the product instead?"
    if refund and re.search(r"how (?:do|can|should) i|how (?:does|do) (?:a |the )?(?:refund|return)",q):
        return handbook("return policy",call) + " If you'd like me to check a particular order, send its number and ask about eligibility."
    personal = oid or re.search(r"\b(my|i|me)\b",q)
    if refund and personal and not re.search(r"policy|window|how long|how many days|how do returns work",q):
        if not oid:
            return "What is your order number? I'll check its eligibility."
        details = call("get_order_details", order_id=oid)
        if "error" in details:
            return details["error"]
        eligibility = call("check_refund_eligibility",order_id=oid)
        if not eligibility["eligible"]:
            return f"{oid}: {eligibility['reason']} [RET-01] I can open a support ticket if you need a review."
        if re.search(r"eligible|qualif|can i|could i|would|am i able|is it possible",q):
            return f"{oid} qualifies. {eligibility['reason']} [RET-01] To prepare it, ask me to start the refund."
        result = call("prepare_refund_request",order_id=oid)
        if "error" in result:
            return result["error"]
        if result["request_status"] == "submitted":
            return f"The simulated refund request for {oid} has already been submitted."
        return f"{oid} qualifies under the returns policy [RET-01]. Review and approve the prepared request below."
    explicit = catalog.named(q)
    if re.search(r"air\s?pods\s+(?:pro|max|[1235])\b|air\s?pods 4 with (?:anc|active noise)",q):
        return "We carry the standard Apple AirPods 4. Which feature would you like to compare on that model?"
    all_items = re.search(r"\bcatalog\b|(?:all|every|list|your|our) (?:of (?:your |the )?)?(?:items?|products?|models?)|what do you (?:sell|carry)",q)
    spec = any(re.search(pattern,q) for pattern in catalog.FIELD_PATTERNS.values())
    buying = re.search(r"stock|availab|recommend|compar|difference|\bbest\b|cheap|under \$?|budget|(?:up to|for|below|at most|less than) \$?\d|price|cost|how much|which (?:one|model)",q)
    if re.search(r"how about|what about|tell me about|tell me more",q) and explicit:
        buying = True
    prior_names = catalog.named(prior_question)
    if not prior_names and previous and any(step["tool"] == "list_products" for step in last.get("trace",[])):
        prior_names = catalog.named(prior_answer)
    if "What matters most to you" in prior_answer and re.search(r"battery|hours|flight|fit|iphone|bass|budget|cheap|value|eq",q):
        return shopping("recommend " + q,explicit or prior_names,call)
    if not explicit and not all_items and prior_names and (spec or re.search(r"\bit\b|\bthey\b|\bthem\b|\bthose\b|\btheir\b|which one|what about|how about",q)):
        names = prior_names
    else:
        names = explicit
    if all_items or buying or (spec and names) or (explicit and len(q.split()) <= 4):
        return shopping(q,[] if all_items else names,call)
    if re.search(r"track|where.*(?:order|package|parcel)|order status|when.*(?:my|arrive)|order details|my order$",q) or (oid and order_id(question) and len(q.split()) <= 3):
        if not oid:
            return "What is your order number? I'll look up its delivery status."
        details = call("check_order_status",order_id=oid)
        if "error" in details:
            return details["error"]
        return f"{oid} · {details['product']} · {details['status']}." + (f" Delivered on {details['delivered']}." if details["delivered"] else "")
    if re.fullmatch(r"(?:my )?(?:headphones|earbuds|speaker|arc one|field mini|loop buds|it) (?:broke|stopped working|doesn't work|is broken)",q):
        return "Let's narrow it down. Does it fail to turn on, lose its Bluetooth connection, or connect but play no sound?"
    return handbook(q,call)


def demo(question, previous, call):
    # Split independent questions, keeping descriptions such as “broken and I want a refund” together.
    parts = re.split(r"\?\s+(?=\w)|\s+and\s+(?=(?:how much|is (?:it|the)|where (?:is|are)|what (?:is|does)|can you track)\b)", question, flags=re.I)
    answers = []
    history = list(previous)
    for part in parts[:4]:
        text = reply(part,history,call)
        answers.append(text)
        history.append({"question":part,"answer":text})
    return "\n\n".join(answers)
