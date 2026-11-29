"""Ordered shop catalog. Prices and stock are simulated for the portfolio demo."""
import re

ITEMS = [
    {"id":"GEAR-01","name":"Apple AirPods 4","aliases":["airpods","air pods"],"kind":"earbuds",
     "price":129,"initial_stock":9,"color":"White","hours":5,
     "battery":"Up to 5 hours per charge or 30 hours including the case.",
     "charging":"USB-C case; five minutes in the case gives about an hour of listening.",
     "weight":"4.3 g per earbud; 32.3 g for the USB-C case.",
     "fit":"Open fit without silicone ear tips.",
     "sound":"H2 chip, Adaptive EQ and Personalized Spatial Audio on compatible Apple devices. This is the standard model without active noise cancellation.",
     "water":"IP54 dust, sweat and water resistance for the buds and case.",
     "connection":"Bluetooth 5.3. Some Apple-specific features require compatible Apple hardware.",
     "url":"https://support.apple.com/en-gb/121203"},
    {"id":"GEAR-02","name":"soundcore P20i","aliases":["soundcore","p20i","p20 i"],"kind":"earbuds",
     "price":29.99,"initial_stock":14,"color":"Black, Oat White, Navy Blue, Pink and Light Blue (manufacturer-listed finishes).",
     "hours":10,"battery":"Up to 10 hours per charge or 30 hours including the case.",
     "charging":"Ten minutes of charging gives up to two hours of listening.",
     "fit":"In-ear buds with ear tips; the case includes a carrying lanyard.",
     "sound":"10 mm drivers emphasize bass. The soundcore app offers 22 EQ presets and customizable controls.",
     "water":"IPX5 for the earbuds; keep the case dry.",
     "connection":"Bluetooth 5.3.","url":"https://www.soundcore.com/uk/products/a3949"},
    {"id":"GEAR-03","name":"Arc One","aliases":["arc one","arc 1"],"kind":"headphones",
     "price":129,"initial_stock":18,"color":"Graphite or Sand","hours":24,
     "battery":"Up to 24 hours per charge.","fit":"Over-ear padded cups.",
     "charging":"USB-C.","sound":"Stereo playback with a wired listening option.",
     "connection":"Bluetooth or a wired audio connection."},
    {"id":"GEAR-04","name":"Field Mini","aliases":["field mini"],"kind":"speaker",
     "price":79,"initial_stock":0,"color":"Moss Green or Charcoal","hours":12,
     "battery":"Up to 12 hours per charge.","charging":"USB-C.","fit":"Portable tabletop speaker.",
     "sound":"Plays aloud for a small room.","connection":"Bluetooth."},
    {"id":"GEAR-05","name":"Loop Buds","aliases":["loop buds"],"kind":"earbuds",
     "price":89,"initial_stock":7,"color":"Midnight Black or Chalk White","hours":6,
     "battery":"Up to 6 hours per charge or 24 hours including the case.",
     "charging":"USB-C charging case.","fit":"In-ear with interchangeable tips.",
     "sound":"Stereo playback.","connection":"Bluetooth."},
]
FIELDS = ("color","battery","charging","fit","sound","water","connection","weight")
FIELD_PATTERNS = {
    "weight":r"weigh|heavy|grams",
    "color":r"colou?r|finish|shade",
    "battery":r"battery|hours|last longer|longest|runtime|long flight|single charge",
    "charging":r"charg(?:e|ing|er)|usb|wireless case",
    "fit":r"\bfit\b|comfort|tips|open.ear|open.fit",
    "sound":r"sound quality|drivers?|bass|noise cancel|spatial|\beq\b|\banc\b",
    "water":r"water|sweat|workout|rain|ip rating",
    "connection":r"bluetooth|connectivity|compatible|compatibility|android|iphone|wired",
}


def named(text):
    return [p["name"] for p in ITEMS if any(re.search(r"\b"+re.escape(a)+r"\b", text, re.I)
                                            for a in [p["name"],*p["aliases"]])]


def rows(db):
    stock = dict(db.execute("SELECT name,stock FROM products"))
    return [{**{k:v for k,v in p.items() if k not in ("aliases","initial_stock")},
             "stock":stock[p["name"]], "origin":"Manufacturer specifications" if p.get("url") else "Fictional Northline specifications"}
            for p in ITEMS]


def source(p):
    text = " ".join(f"{k.title()}: {p[k]}" for k in FIELDS if k in p)
    return {"id":p["id"],"title":p["name"],"text":p["origin"] + ". " + text,"url":p.get("url")}
