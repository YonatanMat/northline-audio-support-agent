"""Guided checks shared by offline and live chat. Progress travels with the saved turn."""
import re

# Each step comes from the cited handbook passage. The title is also a clickable reply.
GUIDES = {
    "Microphone and calls": ("MIC-01", r"mic|calls?|hear me", (
        "In your calling app, select the headset as the microphone input.",
        "Check microphone permission and the mute control, then try the call again.",
        "Record a short voice memo outside the calling app and play it back.")),
    "Charging and power": ("PWR-01", r"charg|power|turn on|dead", (
        "Try a working charging cable and a different power source.",
        "Let the device charge for 15 minutes, unplug it, then press its power button.")),
    "Bluetooth pairing": ("FIX-01", r"pair|bluetooth|connect", (
        "Charge the device before trying to pair it again.",
        "Forget its old entry in your source device's Bluetooth settings and pair it again.")),
    "Quiet or missing sound": ("VOL-01", r"sound|quiet|volume|silent|one ear", (
        "Select your headphones or speaker as the playback output.",
        "Check the volume on both devices and play a different track.",
        "For one silent ear, center the left/right balance. Try a second audio source.")),
    "Music cutting out": ("LINK-01", r"cutting|cuts out|drop|skip|stutter", (
        "Move the audio source close and temporarily disconnect other paired sources.",
        "Try a downloaded track. If that plays cleanly, check the streaming connection.",
        "If downloaded music also skips, forget the device and pair it again.")),
    "Missing delivery": ("PKG-01", r"missing|delivery|parcel|package", (
        "Check the delivery location and any alternate entrance.",
        "Ask other household members whether they took in the parcel.")),
}
START = "Start guided troubleshooting"
NEXT = "Still happening"
FIXED = "That fixed it"
CASE = "Open a case with these checks"
STOP = "Exit guide"


def menu():
    return {"answer":"What would you like to work through?", "guide":{"topic":None},
            "choices":list(GUIDES) + [STOP]}


def step(topic, index):
    source, _, checks = GUIDES[topic]
    state = {"topic":topic, "index":index}
    if index == len(checks):
        return {"guide":state, "choices":[CASE,STOP], "source":source,
                "answer":f"We've worked through all {index} checks for {topic.lower()}. I can attach the steps to a simulated support case so you can add more details there. [{source}]"}
    return {"guide":state, "choices":[FIXED,NEXT,STOP], "source":source,
            "answer":f"{topic} · Check {index+1} of {len(checks)}\n{checks[index]} [{source}]\nDid that resolve the issue?"}


def respond(question, history, call):
    q = question.casefold().strip(" .!?").replace("’","'")
    last = history[-1] if history else {}
    state = last.get("guide")
    starting = re.search(r"\b(?:guide me|walk me through|step.by.step|guided troubleshooting|start (?:a |the )?guide)\b",q)
    if starting or (state is not None and not state.get("topic")):
        for title, (source, pattern, _) in GUIDES.items():
            if q == title.lower() or re.search(pattern,q):
                return step(title,0)
        if starting:
            for doc in last.get("sources",[])[:1]:
                for title,(source,_,_) in GUIDES.items():
                    if doc["id"] == source:
                        return step(title,0)
            return menu()
    if state is None:
        return None
    if q in ("exit guide","stop","cancel","never mind"):
        return {"answer":"Guide closed. What else can I help you with?"}
    topic = state.get("topic")
    if topic not in GUIDES:
        return None
    _, _, checks = GUIDES[topic]
    index = state["index"]
    if index == len(checks) and q in ("yes","yes please","please do",CASE.lower()):
        summary = topic + " unresolved. Customer tried: " + " ".join(checks)
        case = call("create_support_ticket", summary=summary)
        return {"answer":f"Case {case['ticket_id']} contains the checks you tried. Open My cases to see its status and timeline."}
    if index == len(checks) and q in ("no","no thanks"):
        return {"answer":"Okay. The checks remain in your conversation if you need them later."}
    if q in ("that fixed it","fixed","it worked","that worked","yes","it works now"):
        return {"answer":f"Glad that helped with {topic.lower()}. You can revisit the checks in this conversation."}
    if q in ("still happening","no","didn't work","still broken","next","i tried that","still not working"):
        return step(topic,min(index+1,len(checks)))
    return None
