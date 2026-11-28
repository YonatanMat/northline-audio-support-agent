"""Conversational support for the desktop demo, using the same tools as the live agent."""
import re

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
    return [name for name, pattern in PRODUCTS.items() if re.search(r"\b(?:" + pattern + r")\b", text, re.I)]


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
    inventory = bool(re.search(r"stock|availability|available|buy today|left", q))
    budget = re.search(r"(under|less than|below|up to|budget(?: of)?|at most|for)\s*\$?\s*(\d+(?:\.\d+)?)", q)
    pricing = bool(budget or re.search(r"price|cost|how much|cheapest|cheaper|least expensive|afford", q))
    if pricing or names:
        docs = call("search_handbook", query="catalog prices")["passages"]
        catalog = next((d for d in docs if d["id"] == "CAT-01"), None)
        if not catalog:
            return "I couldn't verify the catalog prices."
        options = []
        for sentence in catalog["text"].split(". "):
            price = re.search(r"\$(\d+)", sentence)
            models = products(sentence)
            if price and models and (not names or models[0] in names):
                options.append((int(price[1]), models[0], sentence.rstrip(".")))
        options.sort()
        if budget:
            limit = float(budget[2])
            strict = budget[1] in {"under","below","less than"}
            options = [item for item in options if item[0] < limit or (not strict and item[0] == limit)]
            if not options:
                return "No matching model meets that budget in the current catalog. [CAT-01]"
        if not options:
            return "Which model interests you: Arc One, Loop Buds or Field Mini?"
        lines = []
        for _, name, sentence in options:
            line = sentence + ". [CAT-01]"
            if inventory or budget or "cheapest" in q:
                stock = call("check_product_availability",product=name)["stock"]
                line += f" {stock} units available." if stock else " Out of stock (0 available)."
            lines.append(line)
        if not pricing and not inventory and len(options) > 1:
            lines.append(handbook("Choosing headphones earbuds speaker gift",call))
        return "\n".join(lines)
    if inventory:
        return "Which product would you like me to check: Arc One, Field Mini or Loop Buds?"
    return handbook(q,call)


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
    if re.search(r"stock|availab|recommend|compar|difference|cheaper|cheapest|under \$?|budget|(?:up to|for|below|at most|less than) \$?\d|price|cost|how much|which (?:one|model)|what do you sell",q) or (names and (re.match(r"(?:what|how) about",q) or re.fullmatch(PRODUCTS[names[0]],q))):
        return shopping(q,names,call)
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
