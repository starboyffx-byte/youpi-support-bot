#!/usr/bin/env python3
"""
MCP server for the YouPI Telegram support bot (stdio, newline-delimited JSON-RPC).

Add to an MCP client:
  command: python3
  args: ["/data/user/0/ai.antigem/files/home/projects/youpi-telegram-bot/mcp_server.py"]

Tools let an agent read conversations, reply, approve payments and look up the
YouPI database without opening the Telegram app.
"""
import json
import os
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent


def load_env():
    p = BASE / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()
TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
BOT_DB = os.getenv("BOT_DB") or str(BASE / "data" / "bot.sqlite")
YOUPI_DB = os.getenv("YOUPI_DB") or ""
API = f"https://api.telegram.org/bot{TOKEN}"
IST = timezone(timedelta(hours=5, minutes=30))


def db():
    c = sqlite3.connect(BOT_DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def q(sql, args=()):
    try:
        c = db()
        rows = [dict(r) for r in c.execute(sql, args).fetchall()]
        c.close()
        return rows
    except Exception as e:
        return [{"error": str(e)}]


def one(sql, args=()):
    r = q(sql, args)
    return r[0] if r else None


def esc(s):
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tg(method, **params):
    if not TOKEN:
        return {"ok": False, "description": "TELEGRAM_BOT_TOKEN missing"}
    data = json.dumps(params).encode()
    req = urllib.request.Request(f"{API}/{method}", data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except Exception as e:
        return {"ok": False, "description": str(e)}


def money(p):
    try:
        return f"₹{int(p)/100:,.2f}"
    except Exception:
        return str(p)


# ---------------------------------------------------------------- tools
def t_status(_):
    running = False
    pidf = BASE / "bot.pid"
    if pidf.exists():
        try:
            os.kill(int(pidf.read_text().strip()), 0)
            running = True
        except Exception:
            running = False
    users = one("SELECT COUNT(*) c FROM users") or {}
    open_t = one("SELECT COUNT(*) c FROM tickets WHERE status IN ('awaiting_payment','awaiting_verify')") or {}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    paid = one("SELECT COUNT(*) c, COALESCE(SUM(amount_paise),0) s FROM tickets WHERE status='delivered' AND substr(paid_at,1,10)>=?", (today,))
    paused = one("SELECT v FROM settings WHERE k='paused'")
    last_obs = None
    if YOUPI_DB and Path(YOUPI_DB).exists():
        try:
            c = sqlite3.connect(YOUPI_DB, timeout=5)
            r = c.execute("SELECT ingested_at FROM payment_observations ORDER BY ingested_at DESC LIMIT 1").fetchone()
            c.close()
            last_obs = r[0] if r else None
        except Exception:
            pass
    return {
        "bot_running": running,
        "paused": bool(paused and paused["v"] == "1"),
        "users": users.get("c"),
        "open_tickets": open_t.get("c"),
        "paid_today": (paid or {}).get("c", 0),
        "revenue_today": money((paid or {}).get("s", 0)),
        "last_bank_observation": last_obs,
    }


def t_conversations(a):
    limit = int(a.get("limit") or 20)
    rows = q(
        "SELECT u.tg_id, u.username, u.name, u.state, u.category, u.last_seen, "
        "(SELECT COUNT(*) FROM msgs m WHERE m.tg_id=u.tg_id) msgs "
        "FROM users u ORDER BY u.last_seen DESC LIMIT ?",
        (limit,),
    )
    for r in rows:
        t = one("SELECT id,status,amount_paise,plan FROM tickets WHERE tg_id=? ORDER BY id DESC LIMIT 1", (r.get("tg_id"),))
        r["last_ticket"] = t
    return rows


def t_transcript(a):
    tgid = int(a.get("tg_id"))
    limit = int(a.get("limit") or 40)
    rows = q("SELECT direction,text,created_at FROM msgs WHERE tg_id=? ORDER BY id DESC LIMIT ?", (tgid, limit))
    return list(reversed(rows))


def t_send(a):
    tgid = a.get("tg_id")
    text = a.get("text") or ""
    if a.get("ticket"):
        t = one("SELECT tg_id FROM tickets WHERE id=?", (int(a["ticket"]),))
        if t:
            tgid = t["tg_id"]
    if not tgid or not text:
        return {"ok": False, "error": "tg_id/ticket and text required"}
    r = tg("sendMessage", chat_id=int(tgid), text=text[:4000], parse_mode="HTML")
    try:
        c = db()
        c.execute("INSERT INTO msgs(tg_id,direction,text,created_at) VALUES(?,?,?,?)",
                  (int(tgid), "out", text[:4000], datetime.now(timezone.utc).isoformat(timespec="seconds")))
        c.commit()
        c.close()
    except Exception:
        pass
    return {"ok": r.get("ok"), "description": r.get("description")}


def t_pending(_):
    return q("SELECT id,tg_id,username,name,plan,amount_paise,utr,status,created_at FROM tickets "
             "WHERE status='awaiting_verify' ORDER BY id DESC LIMIT 30")


def t_approve(a):
    tid = int(a.get("ticket"))
    t = one("SELECT * FROM tickets WHERE id=?", (tid,))
    if not t:
        return {"ok": False, "error": "ticket not found"}
    if t["status"] == "delivered":
        return {"ok": True, "note": "already delivered"}
    cat = json.loads((BASE / "kb.json").read_text(encoding="utf-8"))["categories"].get(t["category"], {})
    body = cat.get("plan_priority_text" if t["plan"] == "priority" else "plan_basic_text", "")
    text = (f"✅ <b>Payment received</b> — Ticket #{tid}\n{money(t['amount_paise'])}\n\n"
            f"<b>Aapka solution ({t['plan']} plan)</b>\n{body}\n\n"
            "Agar atkein to yahan likh dein — owner tak pahunch jayega.")
    r = tg("sendMessage", chat_id=t["tg_id"], text=text[:4000], parse_mode="HTML")
    c = db()
    c.execute("UPDATE tickets SET status='delivered', paid_at=COALESCE(paid_at,?), delivered_at=?, updated_at=? WHERE id=?",
              (datetime.now(timezone.utc).isoformat(timespec="seconds"),) * 3 + (tid,))
    c.commit()
    c.close()
    return {"ok": r.get("ok"), "ticket": tid, "delivered": True}


def t_reject(a):
    tid = int(a.get("ticket"))
    t = one("SELECT * FROM tickets WHERE id=?", (tid,))
    if not t:
        return {"ok": False, "error": "ticket not found"}
    c = db()
    c.execute("UPDATE tickets SET status='rejected', updated_at=? WHERE id=?",
              (datetime.now(timezone.utc).isoformat(timespec="seconds"), tid))
    c.commit()
    c.close()
    tg("sendMessage", chat_id=t["tg_id"], text="❌ Payment verify nahi ho payi. Owner se baat karein.")
    return {"ok": True, "ticket": tid, "rejected": True}


def t_stats(_):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows = q("SELECT status, COUNT(*) c, COALESCE(SUM(amount_paise),0) s FROM tickets "
             "WHERE substr(created_at,1,10)>=? GROUP BY status", (today,))
    return {"date": today, "by_status": rows}


def t_lookup(a):
    term = (a.get("query") or "").strip()
    if not term or not YOUPI_DB:
        return {"ok": False, "error": "query required / YOUPI_DB missing"}
    out = {}
    c = sqlite3.connect(YOUPI_DB, timeout=5)
    c.row_factory = sqlite3.Row
    try:
        s = c.execute("SELECT * FROM payment_sessions WHERE order_id=? OR customer_utr=? OR id=? ORDER BY created_at DESC LIMIT 1",
                      (term, term, term)).fetchone()
        if s:
            out["payment_session"] = dict(s)
        o = c.execute("SELECT * FROM payment_observations WHERE bank_reference_number=? ORDER BY ingested_at DESC LIMIT 1",
                      (term,)).fetchone()
        if o:
            out["bank_credit"] = dict(o)
        m = c.execute("SELECT id,business_name,slug,contact_email,contact_phone,created_at FROM merchants "
                      "WHERE contact_email=? OR contact_phone=? OR slug=? LIMIT 1", (term, term, term)).fetchone()
        if m:
            out["merchant"] = dict(m)
            out["receiving_accounts"] = [dict(r) for r in c.execute(
                "SELECT upi_id,payee_name,is_active FROM payment_receiving_accounts WHERE merchant_id=?", (m["id"],))]
        if not out:
            out = {"ok": False, "error": "no record for " + term}
        return out
    finally:
        c.close()


def t_kb(a):
    kb = json.loads((BASE / "kb.json").read_text(encoding="utf-8"))
    cat = a.get("category")
    if cat:
        return kb["categories"].get(cat, {"error": "unknown category", "categories": list(kb["categories"])})
    return {k: {"label": v["label"], "price_hint": v.get("plan_basic")} for k, v in kb["categories"].items()}


TOOLS = [
    {"name": "tg_status", "description": "Bot running? users, open tickets, today's revenue, last bank observation.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "tg_conversations", "description": "Recent conversations with state and last ticket.",
     "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}}},
    {"name": "tg_transcript", "description": "Message history with one user.",
     "inputSchema": {"type": "object", "properties": {"tg_id": {"type": "integer"}, "limit": {"type": "integer"}},
                     "required": ["tg_id"]}},
    {"name": "tg_send", "description": "Send a message to a user (by tg_id or ticket id).",
     "inputSchema": {"type": "object", "properties": {"tg_id": {"type": "integer"}, "ticket": {"type": "integer"},
                                                     "text": {"type": "string"}}, "required": ["text"]}},
    {"name": "tg_pending_payments", "description": "Payments waiting for verification.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "tg_approve", "description": "Approve a ticket and send the full solution.",
     "inputSchema": {"type": "object", "properties": {"ticket": {"type": "integer"}}, "required": ["ticket"]}},
    {"name": "tg_reject", "description": "Reject a ticket payment.",
     "inputSchema": {"type": "object", "properties": {"ticket": {"type": "integer"}}, "required": ["ticket"]}},
    {"name": "tg_stats", "description": "Today's tickets by status.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "youpi_lookup", "description": "Look up a UTR / order id / session id / merchant email-phone in the YouPI database.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "kb_get", "description": "Read the knowledge base (all categories or one).",
     "inputSchema": {"type": "object", "properties": {"category": {"type": "string"}}}},
]

HANDLERS = {
    "tg_status": t_status, "tg_conversations": t_conversations, "tg_transcript": t_transcript,
    "tg_send": t_send, "tg_pending_payments": t_pending, "tg_approve": t_approve,
    "tg_reject": t_reject, "tg_stats": t_stats, "youpi_lookup": t_lookup, "kb_get": t_kb,
}


def handle(req):
    method = req.get("method")
    rid = req.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "youpi-telegram", "version": "1.0.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = req.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        fn = HANDLERS.get(name)
        if not fn:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"unknown tool {name}"}}
        try:
            out = fn(args)
        except Exception as e:
            out = {"ok": False, "error": str(e)}
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, default=str)}],
            "isError": False}}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"unknown method {method}"}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        resp = handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
