"""Chunk retrieval with local lexical ranking or cached OpenAI embeddings."""
import hashlib
import json
import math
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

HANDBOOK = Path(__file__).parent / "knowledge" / "handbook.md"
GROUPS = ("returns return refund refunds reimbursement money back send back",
          "shipping ship delivery dispatch tracking postage international overseas",
          "warranty guarantee defect defects broken manufacturing",
          "pairing pair bluetooth connection connect troubleshooting sound audio balance",
          "invoice receipt invoices receipts", "catalog products cost price pricing",
          "company shop about northline hours hours")
STOP = set(("what is the a an i my you your are do does for it to how can on of and me tell about "
            "northline who won where that this in with if have has from any get please could would "
            "will by be want like just am was did when much long there they them help needs need").split())

# Customer wording often differs from the handbook headings. Each pattern points
# to a source, so an offline answer and the expanded citation always agree.
TOPICS = {
    "SET-01": r"first.time|initial setup|set ?up my new|unbox",
    "PC-01": r"switch.*(?:phone|laptop|computer)|two devices|multipoint|simultaneous connections",
    "WIRE-01": r"wired (?:connection|listening)|aux (?:cable|port)|headphone jack",
    "GIFT-01": r"received.*gift|gift (?:recipient|return)|return a gift",
    "SPLIT-01": r"partial.*order|only (?:one|part).*arrived|separate parcel|part of my order",
    "CASE-01": r"case timeline|reopen.*case|follow up.*case",
    "PWR-01": r"won'?t (?:turn on|charge)|not (?:charging|turning on)|won'?t power|dead|charging case",
    "BAT-01": r"battery|dies (?:fast|quickly)|runs? out of (?:juice|power)",
    "MIC-01": r"microphone|\bmic\b|hear me|hear my voice|muted",
    "VOL-01": r"no sound|too quiet|low volume|barely hear|silent|sound (?:only )?on one side|one ear",
    "LINK-01": r"cut(?:s|ting)? out|drop(?:s|ping)?|disconnects|stutter|skipping",
    "SYNC-01": r"out of sync|delay|latency|lag|lip sync",
    "FIX-01": r"pair(?:ing)?|won'?t connect|bluetooth settings|one-sided",
    "FIT-01": r"ear ?tips|fall(?:s|ing)? out|clean|fit in my ears",
    "WATER-01": r"water|rain|wet|sweat",
    "PKG-01": r"never arrived|can'?t find (?:my |the )?(?:parcel|package)|says delivered|missing package",
    "DMG-01": r"wrong (?:item|model|product)|arrived (?:broken|damaged)|damaged (?:box|parcel)|missing (?:accessor|cable)",
    "ADR-01": r"address|reroute|redirect",
    "CAN-01": r"cancel|changed my mind",
    "EXC-01": r"exchange|swap|replacement model",
    "PAY-01": r"charged twice|billed twice|duplicate|double charge|payment|billing",
    "DISC-01": r"discount|coupon|promo",
    "REST-01": r"restock|back in stock|reserve|reservation",
    "PACK-01": r"pack (?:it|a return)|return label|mail (?:it|the item) back|return shipping",
    "FAQ-01": r"receipt|invoice|proof of purchase",
    "BUY-01": r"recommend|which (?:one|model)|choos|compare|difference|gift",
    "CAT-01": r"catalog|catalogue|how much|price|cost|what do you sell",
    "RET-01": r"refund|return window|return policy|money back",
    "SHIP-01": r"ship|delivery time|overseas|international|expedited",
    "WAR-01": r"warranty|guarantee|manufacturing defect",
    "CO-01": r"opening hours|weekend|about northline|who (?:is|are) northline",
}


def post(endpoint, payload, key):
    request = Request("https://api.openai.com/v1/" + endpoint, json.dumps(payload).encode(),
                      {"Authorization": "Bearer " + key, "Content-Type":"application/json"})
    try:
        with urlopen(request, timeout=35) as response:
            return json.load(response)
    except HTTPError as exc:
        hints = {401:"The API key was rejected. Check the key and try again.",
                 403:"This project lacks permission for the requested API operation.",
                 404:"This model is unavailable for your API project. Check OPENAI_MODEL.",
                 400:"The model rejected the request. Check that it supports the configured request options.",
                 429:"The API rate limit was reached. Wait briefly and retry."}
        hint = hints.get(exc.code,"Try again or check the OpenAI service status.")
        if exc.code == 429:
            try:
                error = json.loads(exc.read(8192)).get("error",{})
                if isinstance(error,dict) and error.get("code") == "insufficient_quota":
                    hint = "Your API project has insufficient quota. Check API billing and available credits."
            except (ValueError, AttributeError):
                pass
        raise RuntimeError(f"OpenAI HTTP {exc.code}. {hint}") from None
    except (URLError, TimeoutError):
        raise RuntimeError("OpenAI could not be reached. Retry the message.") from None


def chunks():
    result = []
    for section in HANDBOOK.read_text(encoding="utf-8").split("\n## ")[1:]:
        heading, body = section.strip().split("\n", 1)
        code, title = heading.split(" | ")
        result.append({"id":code, "title":title, "text":body.strip()})
    return result


def terms(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP


def cosine(a, b):
    length = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    return sum(x*y for x,y in zip(a,b,strict=True)) / length if length else 0


def search(db, query, key=None):
    docs = chunks()
    if key:
        model = "text-embedding-3-small"
        texts = [d["title"] + "\n" + d["text"] for d in docs]
        vectors = {}
        missing = []
        for text in texts:
            digest = hashlib.sha256(text.encode()).hexdigest()
            row = db.execute("SELECT vector FROM vectors WHERE model=? AND digest=?", (model,digest)).fetchone()
            if row:
                vectors[text] = json.loads(row[0])
            else:
                missing.append((text,digest))
        inputs = [text for text,_ in missing] + [query]
        data = sorted(post("embeddings", {"model":model,"input":inputs}, key)["data"], key=lambda d:d["index"])
        if len(data) != len(inputs):
            raise RuntimeError("Embedding service returned an incomplete batch.")
        for (text,digest), item in zip(missing, data):
            vectors[text] = item["embedding"]
            db.execute("INSERT OR IGNORE INTO vectors VALUES (?,?,?)", (model,digest,json.dumps(vectors[text])))
        scores = [cosine(vectors[text], data[-1]["embedding"]) for text in texts]
        threshold = 0.32
    else:
        words = terms(query)
        scores = []
        for doc in docs:
            title = terms(doc["title"])
            body = terms(doc["text"])
            score = 3*len(words & title) + len(words & body)
            if re.search(TOPICS.get(doc["id"], r"(?!)"), query.lower().replace("’", "'")):
                score += 12
            for group in GROUPS:
                synonyms = terms(group)
                if words & synonyms and title & synonyms:
                    score += 2
            scores.append(score)
        threshold = 2
    ranked = sorted(zip(scores,docs), key=lambda pair:pair[0], reverse=True)
    return [doc for score,doc in ranked[:3] if score >= threshold]
