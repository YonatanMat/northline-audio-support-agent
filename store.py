"""SQLite records for a local, fictional support desk."""
import json
import sqlite3
import catalog
from datetime import date, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products(name TEXT PRIMARY KEY, stock INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, customer INTEGER REFERENCES customers,
    product TEXT REFERENCES products, status TEXT, delivered TEXT);
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, customer INTEGER REFERENCES customers);
CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, session TEXT REFERENCES sessions,
    question TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS refunds(order_id TEXT PRIMARY KEY REFERENCES orders,
    session TEXT REFERENCES sessions, status TEXT);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, session TEXT REFERENCES sessions,
    summary TEXT, UNIQUE(session, summary));
CREATE TABLE IF NOT EXISTS vectors(model TEXT, digest TEXT, vector TEXT, PRIMARY KEY(model,digest));
CREATE TABLE IF NOT EXISTS ticket_events(id INTEGER PRIMARY KEY, ticket INTEGER NOT NULL REFERENCES tickets,
    kind TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS ticket_event_lookup ON ticket_events(ticket,id);
"""


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def initialize(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = connect(path)
    try:
        with db:
            seed(db)
    finally:
        db.close()


def seed(db):
    db.executescript(SCHEMA)
    db.executemany("INSERT OR IGNORE INTO customers VALUES (?,?)", [(1,"Jamie"),(2,"Alex")])
    db.executemany("INSERT OR IGNORE INTO products VALUES (?,?)",
                   [(p["name"],p["initial_stock"]) for p in catalog.ITEMS])
    recent = (date.today() - timedelta(days=14)).isoformat()
    older = (date.today() - timedelta(days=45)).isoformat()
    db.executemany("INSERT OR IGNORE INTO orders VALUES (?,?,?,?,?)", [
        ("NL-1042",1,"Arc One","Delivered",recent),
        ("NL-1043",1,"Loop Buds","In transit",None),
        ("NL-1044",1,"Field Mini","Delivered",older),
        ("NL-2099",2,"Arc One","Delivered",recent)])


def history(db, session, limit=40):
    rows = db.execute("SELECT question,result FROM turns WHERE session=? ORDER BY id DESC LIMIT ?",
                      (session, limit)).fetchall()
    return [{"question": r["question"], **json.loads(r["result"])} for r in reversed(rows)]


def tickets(db, session):
    cases = {}
    for row in db.execute("SELECT id,summary FROM tickets WHERE session=? ORDER BY id DESC",(session,)):
        cases[row["id"]] = {"id":f"TK-{row['id']:04d}", "summary":row["summary"],
                            "status":"Open", "events":[]}
    events = db.execute("""SELECT e.ticket,e.kind,e.note,e.created FROM ticket_events e
        JOIN tickets t ON t.id=e.ticket WHERE t.session=? ORDER BY e.id""",(session,))
    for event in events:
        case = cases[event["ticket"]]
        case["events"].append({k:event[k] for k in ("kind","note","created")})
        if event["kind"] in ("Resolved","Reopened"):
            case["status"] = "Resolved" if event["kind"] == "Resolved" else "Open"
    return list(cases.values())


def update_ticket(db, session, reference, action, note):
    case = next((t for t in tickets(db,session) if t["id"] == reference),None)
    if not case:
        raise ValueError("Ticket unavailable in this conversation.")
    if action == "note":
        if not isinstance(note,str) or not 0 < len(note.strip()) <= 800:
            raise ValueError("Enter a note of 1 to 800 characters.")
        kind, note = "Note", note.strip()
        if case["status"] == "Resolved":
            raise ValueError("Reopen this ticket before adding a note.")
        if case["events"] and case["events"][-1]["note"] == note and case["events"][-1]["kind"] == kind:
            return
    elif action in ("resolve","reopen"):
        kind, note = ("Resolved","") if action == "resolve" else ("Reopened","")
        if (action == "resolve") == (case["status"] == "Resolved"):
            return
    else:
        raise ValueError("Unknown ticket action.")
    db.execute("INSERT INTO ticket_events(ticket,kind,note) VALUES (?,?,?)",
               (int(reference[3:]),kind,note))


def order_details(db, session, order_id):
    row = db.execute("""SELECT o.id,o.product,o.status,o.delivered,r.status AS refund_status
        FROM orders o JOIN sessions s ON o.customer=s.customer
        LEFT JOIN refunds r ON r.order_id=o.id AND r.session=s.id
        WHERE s.id=? AND o.id=?""",
                     (session, order_id.upper())).fetchone()
    return dict(row) if row else {"error":"Order unavailable for this customer."}


def eligibility(db, session, order_id):
    order = order_details(db, session, order_id)
    if "error" in order:
        return order
    age = (date.today()-date.fromisoformat(order["delivered"])).days if order["delivered"] else None
    allowed = age is not None and 0 <= age <= 30
    reason = ("Within the 30-day return window." if allowed else
              "Delivery is pending." if age is None else "Outside the 30-day return window.")
    return {**order, "eligible":allowed, "reason":reason, "source":"RET-01"}


def prepare(db, session, order_id):
    result = eligibility(db, session, order_id)
    if result.get("eligible"):
        db.execute("INSERT OR IGNORE INTO refunds VALUES (?,?, 'pending')", (result["id"], session))
        row = db.execute("SELECT session,status FROM refunds WHERE order_id=?", (result["id"],)).fetchone()
        if row["session"] != session:
            return {"error":"A request for this order exists in another conversation."}
        result["request_status"] = row["status"]
    return result


def approve(db, session, order_id):
    result = eligibility(db, session, order_id)
    row = db.execute("SELECT status FROM refunds WHERE order_id=? AND session=?", (order_id,session)).fetchone()
    if not row or "error" in result:
        raise ValueError("No matching refund request.")
    if row["status"] != "submitted" and not result["eligible"]:
        raise ValueError("This request is no longer eligible.")
    db.execute("UPDATE refunds SET status='submitted' WHERE order_id=? AND session=?", (order_id,session))
    return {"order_id":order_id, "status":"submitted"}
