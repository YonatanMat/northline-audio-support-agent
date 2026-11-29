"""Keep a shopper's constraints and calculate comparisons from current catalog rows."""
import re
import math
from decimal import Decimal

import catalog

NUMBERS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(),range(1,13)))
COLORS = ("black","white","blue","pink","green","sand","graphite","charcoal")
UNLISTED = r"\b(aptx(?: lossless| adaptive)?|ldac|aac codec|multipoint|latency in ms|repairability)\b"

# Live models translate free-form requirements into this schema. Both chat modes
# apply the same filter, using the database's current stock.
_PROPERTIES = {
    "kind":{"type":"string","enum":["all","earbuds","headphones","speaker"]},
    "models":{"type":"array","items":{"type":"string"}},
    "budget":{"type":["number","null"]},
    "strict":{"type":"boolean"},
    "hours":{"type":["number","null"]},
    "runtime_basis":{"type":"string","enum":["single charge","including case"]},
    "fit":{"type":"string","enum":["any","open fit","ear tips","over-ear"]},
    "colors":{"type":"array","items":{"type":"string"}},
}
FILTER_TOOL = {"type":"function","name":"match_products","strict":True,
               "description":"Filter in-stock catalog models against ALL current requirements. Supply revised preferences including earlier requirements. Use null or [] for unrestricted fields. Distinguish uninterrupted runtime from total runtime including the case. Budget is demo USD.",
               "parameters":{"type":"object","properties":_PROPERTIES,
                             "required":list(_PROPERTIES),"additionalProperties":False}}


def tool_state(args,rows):
    if (set(args) != set(_PROPERTIES) or args["kind"] not in _PROPERTIES["kind"]["enum"]
            or args["fit"] not in _PROPERTIES["fit"]["enum"] or args["runtime_basis"] not in _PROPERTIES["runtime_basis"]["enum"]
            or type(args["strict"]) is not bool):
        raise ValueError("Supply the complete filter with a supported product category.")
    state = {"strict":args["strict"]}
    if args["kind"] != "all":
        state["kind"] = args["kind"]
    if args["fit"] != "any":
        state["fit"] = args["fit"]
    if args["runtime_basis"] == "including case":
        state["with_case"] = True
    for field in ("budget","hours"):
        val = args[field]
        if val is not None:
            if type(val) not in (int,float) or not 0 <= val <= 1_000_000 or not math.isfinite(val):
                raise ValueError("Budget and hours must be nonnegative numbers.")
            state[field] = val
    for field in ("models","colors"):
        values = args[field]
        if not isinstance(values,list) or len(values)>20 or any(not isinstance(v,str) or not v.strip() or len(v)>100 for v in values):
            raise ValueError("Use a list of short names for models and colors.")
        if values:
            state[field] = list(dict.fromkeys(values if field=="models" else (v.lower() for v in values)))
    if set(state.get("models",[])) - {p["name"] for p in rows}:
        raise ValueError("Use exact model names from the catalog.")
    return state


def names_in_order(text):
    names = catalog.named(text)
    def position(name):
        item = next(p for p in catalog.ITEMS if p["name"] == name)
        return min(m.start() for alias in [name,*item["aliases"]]
                   if (m := re.search(r"\b"+re.escape(alias)+r"\b",text,re.I)))
    return sorted(names,key=position)


def prepare(question, previous):
    q = question.lower().replace("’","'").strip()
    old = previous[-1].get("shopper") if previous else None
    # Do not interpret order numbers or technical complaints as shopping constraints.
    if re.search(r"\bnl-\d|refund|warranty|support ticket|my order|not charging|won't connect|stopped working|cuts out|cutting out",q):
        return old,None
    if re.search(r"start (?:shopping )?over|reset (?:my )?(?:budget|preferences|shortlist)|forget my shopping",q):
        return None,"Shopping preferences cleared. What are you looking for?"
    names = names_in_order(q)
    if re.search(r"all (?:of )?(?:your |the )?(?:items|products)|whole catalog|entire catalog",q):
        return {},None
    price = re.search(r"(under|below|less than|up to|at most|no more than|budget(?: of)?|spend|limit(?: of)?)\s*(?:is\s*)?\$?\s*(\d+(?:\.\d+)?)",q)
    duration = re.search(r"\b(\d+(?:\.\d+)?|"+"|".join(NUMBERS)+r")[ -]hours?\b",q)
    open_fit = re.search(r"open[ -]fit|(?:no|without|hate|avoid|can't stand) (?:silicone |rubber )?(?:ear )?tips",q)
    kind = re.search(r"\b(earbuds?|headphones?|speakers?)\b",q)
    ordinal = re.search(r"\b(first|second|third|former|latter|last) (?:one|pair|option|model)\b|\b(the former|the latter)\b",q)
    unknown = re.search(UNLISTED,q)
    delta = re.search(r"how much (?:extra|more|less|cheaper)|price (?:gap|difference)|difference in price|how many (?:more )?hours|how much longer",q)
    colors = [color for color in COLORS if re.search(r"\b"+color+r"\b",q)]
    fresh = bool(re.search(r"\b(?:compare|versus|vs\.?|between)\b",q) and len(names)>=2)
    buy = bool(names or kind or price or fresh or re.search(r"\b(?:best|recommend|shop|buy|catalog|products|earphones)\b",q))
    follow = bool(old and (ordinal or delta or unknown or duration or colors or open_fit or
                          re.search(r"actually|instead|what if|what about|how about|why|those|them|the other|which one|my budget|no budget|ignore.*budget",q)))
    if not buy and not follow:
        return old,None
    state = dict(old or {}) if not fresh else {}
    if kind:
        state["kind"] = {"earbud":"earbuds","headphone":"headphones","speaker":"speaker"}[kind[1].rstrip("s")]
    if price:
        state.update(budget=float(price[2]),strict=price[1] in ("under","below","less than"))
    if re.search(r"no budget|ignore (?:the |my )?budget|any price",q):
        state.pop("budget",None)
    if duration:
        state["hours"] = float(NUMBERS.get(duration[1],duration[1]))
        state["with_case"] = bool(re.search(r"(?:including|with|from) (?:the |its |their )?(?:charging )?case",q))
    if open_fit:
        state["fit"] = "open fit"
    if re.search(r"(?:any|either) fit|tips are (?:fine|okay|ok)|don't mind (?:ear )?tips",q):
        state.pop("fit",None)
    if colors and not re.search(r"what colou?r|which colou?r",q):
        state["colors"] = colors
    if re.search(r"any colou?r|colou?r doesn't matter",q):
        state.pop("colors",None)
    if delta and len(names) < 2 and len((old or {}).get("shown",[])) == 2:
        state["models"] = old["shown"]
    elif names:
        state["models"] = names
    if ordinal:
        shown = (old or {}).get("shown",[])
        index = {"first":0,"former":0,"second":1,"third":2,"last":-1,"latter":-1}[ordinal[0].replace("the ","").split()[0]]
        if not shown or index >= len(shown):
            return state,"Which model did you mean? Give me its name so I compare the right pair."
        state["models"] = [shown[index]]
    if not names and not ordinal and not delta and old and re.search(r"\b(?:it|that one|that pair)\b",q) and (
            unknown or any(re.search(pattern,q) for pattern in catalog.FIELD_PATTERNS.values())):
        shown = old.get("shown",[])
        if len(shown)>1:
            state["pending_detail"] = q
            return state,"Which model do you mean: " + " or ".join(shown) + "?"
        if shown:
            state["models"] = shown
    # A simple standalone catalog question still uses the regular catalog response.
    action = None
    pending = state.pop("pending_detail",None)
    if pending and (names or ordinal):
        absent = re.search(UNLISTED,pending)
        action = ("unknown",absent[1]) if absent else ("details",pending)
    elif unknown and state.get("models"):
        action = ("unknown",unknown[1])
    elif delta:
        action = ("difference","hours" if "hour" in q or "longer" in q else "price")
    elif ordinal:
        action = ("details",q)
    elif open_fit or duration or (follow and any(k in state for k in ("budget","hours","colors","fit"))) or (price and (kind or colors)) or (colors and kind):
        action = ("match",q)
    elif fresh:
        action = ("details",q)
    return state,action


def advise(state, action, rows):
    if not isinstance(action,tuple):
        return action
    mode, detail = action
    by_name = {p["name"]:p for p in rows}
    pool = [by_name[n] for n in state.get("models",by_name) if n in by_name]
    if mode == "unknown":
        return "I don't have a verified " + detail + " specification for " + " or ".join(p["name"] for p in pool) + ". I wouldn't rely on that feature when choosing."
    if mode == "difference":
        if len(pool)!=2:
            return "Which two models should I compare?"
        state["shown"] = [p["name"] for p in pool]
        low,high = sorted(pool,key=lambda p:p[detail])
        diff = Decimal(str(high[detail])) - Decimal(str(low[detail]))
        metric = f"{diff:g} more hours per charge" if detail=="hours" else f"\u0024{diff:.2f} more at demo prices"
        if not diff:
            return f"{low['name']} and {high['name']} have the same {'rated runtime' if detail=='hours' else 'demo price'}. [{low['id']}] [{high['id']}]"
        verb = "costs" if detail == "price" else "is rated for"
        return f"{high['name']} {verb} {metric} than {low['name']}. [{high['id']}] [{low['id']}]"
    if mode == "details":
        state["shown"] = [p["name"] for p in pool]
        fields = [k for k,v in catalog.FIELD_PATTERNS.items() if re.search(v,detail)] or ["fit","battery","sound"]
        return "\n".join(f"{p['name']} — " + " ".join(p.get(k,"The catalog doesn't specify "+k+".") for k in fields) + f" [{p['id']}]" for p in pool)
    if state.get("kind"):
        pool = [p for p in pool if p["kind"] == state["kind"]]
    budget = state.get("budget")
    hours = state.get("hours",0)
    def runtime(p):
        if state.get("with_case"):
            total = re.search(r"(\d+) hours including the case",p["battery"])
            return int(total[1]) if total else None
        return p["hours"]
    def conflicts(p):
        reasons = []
        if budget is not None and (p["price"] > budget or (state.get("strict") and p["price"] == budget)):
            reasons.append(f"it costs \u0024{p['price']:g} (your limit is \u0024{budget:g})")
        if hours and runtime(p) is None:
            reasons.append("we have no verified case-inclusive runtime")
        elif hours and runtime(p) < hours:
            basis = "including the case" if state.get("with_case") else "per charge"
            reasons.append(f"it is rated for only {runtime(p)} hours {basis}")
        fit = state.get("fit")
        if fit and (fit not in p["fit"].lower() or (fit == "ear tips" and "without" in p["fit"].lower())):
            reasons.append("its fit is described as " + p["fit"].rstrip(".").lower())
        if state.get("colors") and not any(c in p["color"].lower() for c in state["colors"]):
            reasons.append("its listed finishes are "+p["color"].rstrip("."))
        if not p["stock"]:
            reasons.append("it is out of stock")
        return reasons
    ranked = sorted(pool,key=lambda p:(len(conflicts(p)),p["price"]))
    matches = [p for p in ranked if not conflicts(p)]
    state["shown"] = [p["name"] for p in matches or ranked[:2]]
    if not matches:
        alternatives = [f"{p['name']} misses because " + " and ".join(conflicts(p)) + f". [{p['id']}]" for p in ranked[:2]]
        return "No in-stock option meets all those requirements. " + " ".join(alternatives) + " Which requirement can flex?"
    return "\n".join(f"{p['name']} — \u0024{p['price']:g} in the demo shop, rated for up to {p['hours']} hours on one charge."
                     + (f" Up to {runtime(p)} hours including the case." if state.get("with_case") and runtime(p) else "")
                     + (f" {p['fit']}" if state.get("fit") else "")
                     + (f" Finishes: {p['color'].rstrip('.')}." if state.get("colors") else "")
                     + f" [{p['id']}]" for p in matches)
