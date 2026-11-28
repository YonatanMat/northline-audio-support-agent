"""Customer-reported facts for an ongoing issue. Order facts come from tools."""
import re
from datetime import date

from demo import order_id, products

START = "Help resolve a product issue"
REVIEW = "Open the review ticket"
SYMPTOMS = {
    "audio cutting out": r"cut(?:s|ting)? out|stutter|dropouts?|skips",
    "no sound": r"no sound|silent|can't hear anything",
    "charging failure": r"won't charge|not charging|won't turn on",
    "microphone trouble": r"can't hear me|mic(?:rophone)? (?:fails|doesn't work)",
    "pairing failure": r"won't (?:pair|connect)|can't connect",
    "device stopped working": r"stopped working|doesn't work|is broken|\bbroke\b",
}
CONSENT = re.compile(r"^(?:please )?(?:open|create|file|start) (?:a |the |my )?(?:review |support |warranty )?(?:case|ticket|review)(?: please)?$")


def update(previous, question):
    """Return a snapshot and whether this message advances the active resolution."""
    q = question.casefold().replace("’","'").strip(" .!?")
    old = previous[-1].get("resolution") if previous else None
    symptom = next((s for s,pattern in SYMPTOMS.items() if re.search(pattern,q)),None)
    requested_review = bool(re.search(r"replacement|replace it|warranty review",q))
    start = q == START.lower()
    personal_fault = symptom and products(q) and re.search(r"\bmy\b",q) and not re.search(r"refund|money back|return",q)
    if not old and not (start or personal_fault or requested_review and (symptom or products(q))
                        or symptom and re.search(r"\b(?:already|i tried|i tested)\b",q)):
        return None, False
    if start or not old:
        case = {"product":None, "order_id":None, "symptom":None, "checks":[],
                "outcome":"troubleshooting", "ticket":None, "review_offered":False}
    else:
        case = {**old, "checks":list(old["checks"])}
    if q in {"end this issue","forget this issue","close this issue"}:
        return None, True
    if q in {"show my issue summary","resume my issue"}:
        return case, True
    if case["ticket"] and not start:
        return case, False

    explicit_models = [name for name in ("Arc One","Field Mini","Loop Buds") if name.lower() in q]
    models = explicit_models or products(q)
    oid = order_id(q)
    # Questions about other items, deliveries or policies are independent of corrections.
    if not start and old and re.search(r"\bin stock\b|how much|^track\b|what is (?:the|your) .*policy",q):
        case["review_offered"] = False
        return case, False
    changed = False
    if models and len(models) == 1 and (not case["product"] or symptom or re.search(r"actually|meant|correction|it's the|it is the",q)):
        if case["product"] != models[0]:
            case["product"] = models[0]
            case["order_id"] = None
            changed = True
    if oid:
        case["order_id"] = oid
        changed = True
    if symptom:
        case["symptom"] = symptom
        if "left" in q:
            case["symptom"] += " on the left side"
        changed = True
    if not case["symptom"] and old and case.get("waiting") == "symptom" and not start and not models and not oid:
        case["symptom"] = question.strip()[:220]
        changed = True
    outcome = None
    if re.search(r"just .*troubleshoot|no replacement|don't want (?:a )?replacement|fix it instead",q):
        outcome = "troubleshooting"
    elif re.search(r"refund instead|want (?:a |my )?refund|money back",q):
        outcome = "refund"
    elif requested_review:
        outcome = "replacement"
    if outcome:
        case["outcome"] = outcome
        changed = True
    if re.search(r"(?:tried|already|again|re-?paired).*pair|pair(?:ing|ed)? .*again|re-?paired",q) and not re.search(r"haven't|have not|didn't|did not",q):
        if "paired again" not in case["checks"]:
            case["checks"].append("paired again")
        changed = True
    else:
        reported = re.search(r"\bi (?:already )?(?:tried|tested|checked) ([^.!?]{2,140})",q)
        if reported and reported[0] not in case["checks"]:
            case["checks"].append(reported[0])
            changed = True
    if re.search(r"(?:another|second|different) (?:phone|device|source|computer|laptop)",q) and not re.search(r"haven't|have not|didn't|did not|should i",q):
        passed = bool(re.search(r"works (?:fine|normally|on)|only (?:on|happens on) (?:my |the )?first|no issue|no problem",q))
        failed = re.search(r"happens|persists|too|as well|same (?:thing|problem|issue)|still|also (?:cuts|fails)",q)
        case["checks"] = [c for c in case["checks"] if not c.startswith("second device:")]
        status = "works normally" if passed else "issue persists" if failed else "result unknown"
        case["checks"].append("second device: " + status)
        changed = True
    elif case.get("waiting") == "device" and q in ("yes","same issue","same problem","no","works fine","works normally"):
        case["checks"] = [c for c in case["checks"] if not c.startswith("second device:")]
        case["checks"].append("second device: " + ("issue persists" if q in ("yes","same issue","same problem") else "works normally"))
        changed = True
    if changed:
        case.pop("waiting",None)
    if changed:
        case["review_offered"] = False
    related = changed or start or q in {"yes","yes please","no","no thanks","what next","continue","resume my issue","prepare the refund","start the refund"} or CONSENT.fullmatch(q)
    if not related:
        case["review_offered"] = False
    return case, bool(related)


def missing(case):
    needed = [field for field in ("product","symptom") if not case[field]]
    if case.get("waiting") == "device":
        needed.append("result on a second device")
    if case["outcome"] in ("replacement","refund") and not case["order_id"]:
        needed.append("order number")
    return needed


def summary(case):
    return (f"Product: {case['product'] or 'unknown'}. Symptom: {case['symptom'] or 'unknown'}. "
            f"Customer tried: {', '.join(case['checks']) or 'no checks reported'}. "
            f"Preferred outcome: {case['outcome']}. Order: {case['order_id'] or 'unknown'}.")


def consent(case, question):
    q = question.casefold().strip(" .!?")
    return case["review_offered"] and (bool(CONSENT.fullmatch(q)) or q in ("yes","yes please"))


def offline(case, question, call):
    q = question.casefold().strip(" .!?")
    if q == "show my issue summary":
        return summary(case)
    if case["ticket"]:
        return f"Your issue is recorded in {case['ticket']}. Open My cases to follow up."
    if consent(case,question):
        result = call("create_support_ticket",summary=summary(case))
        return f"Review ticket {result['ticket_id']} includes your corrected details and checks. A specialist will review the request."
    if case["review_offered"] and q in ("no","no thanks"):
        case["review_offered"] = False
        return "Okay. Your issue summary is saved if you want to resume later."
    if not case["symptom"]:
        case["waiting"] = "symptom"
        return "What is going wrong, which product is involved, and what have you tried so far?"
    if not case["product"]:
        return "Which product is affected: Arc One, Loop Buds or Field Mini?"
    second = next((c for c in case["checks"] if c.startswith("second device:")),None)
    if case["outcome"] != "refund" and case["symptom"] != "charging failure" and (
            not second or second.endswith("result unknown")):
        case["waiting"] = "device"
        return f"For {case['product']}, does the same problem happen on a second device? Tell me whether it works there or the issue persists."
    if case["outcome"] == "troubleshooting":
        if case["symptom"] == "charging failure":
            return "Which power checks have you tried? Tell me about the cable and power source, or ask for a warranty review."
        if second == "second device: works normally":
            return "That narrows it to the first source. Check its playback output and audio settings. Your product and earlier checks are saved."
        return "The issue occurred across devices. We can check warranty review options if you want a replacement."
    if not case["order_id"]:
        return "What is your order number? I'll check the product and delivery record."
    details = call("get_order_details",order_id=case["order_id"])
    if "error" in details or details["product"] != case["product"]:
        case["order_id"] = None
        return "I couldn't match that order to this product on your account. Which order number should I check?"
    if case["outcome"] == "refund":
        eligibility = call("check_refund_eligibility",order_id=details["id"])
        if eligibility["eligible"] and re.search(r"prepare|start (?:the |my )?refund",q):
            result = call("prepare_refund_request",order_id=details["id"])
            return result.get("error") or f"Refund request {result['request_status']}. Check the approval panel."
        return f"{details['id']}: {eligibility['reason']} [RET-01]" + (" Ask me to prepare the refund when ready." if eligibility["eligible"] else "")
    policy = call("search_handbook",query="limited warranty manufacturing defects from delivery")
    if not any(doc["id"] == "WAR-01" for doc in policy["passages"]):
        return "I couldn't verify the warranty policy for this review."
    if not details["delivered"]:
        return f"{details['id']} is still in transit. Is there a different delivered order for this item?"
    delivered = date.fromisoformat(details["delivered"])
    try:
        anniversary = delivered.replace(year=delivered.year + 1)
    except ValueError:  # February 29 in a leap year.
        anniversary = date(delivered.year + 1,2,28)
    timing = ("The recorded delivery is within the one-year window." if delivered <= date.today() <= anniversary
              else "The recorded delivery is outside the standard one-year window. A specialist can review the details.")
    case["review_offered"] = True
    return (f"{details['product']} was delivered on {delivered}. The limited warranty covers manufacturing defects for one year from delivery. "
            f"{timing} A specialist must assess the fault before confirming any replacement. [WAR-01] "
            "Would you like me to open a review ticket with your checks?")
