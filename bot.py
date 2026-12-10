#!/usr/bin/env python3
"""
YouPI Telegram Support Bot
--------------------------
Auto triage -> free half-diagnosis -> paid full solution (UPI QR) -> delivery.

Run:  python3 bot.py
Config: .env (see .env.example)
"""
import asyncio
import io
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiohttp
import segno

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
LOGS = BASE / "logs"
DATA.mkdir(exist_ok=True)
LOGS.mkdir(exist_ok=True)
IST = timezone(timedelta(hours=5, minutes=30))


# ---------------------------------------------------------------- config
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

BOT_TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
OWNER_ID = int(os.getenv("OWNER_TG_ID") or 0)
UPI_ID = (os.getenv("UPI_ID") or "").strip()
UPI_NAME = (os.getenv("UPI_NAME") or "").strip()
PRICE_BASIC = int(os.getenv("PRICE_BASIC") or 2000)
PRICE_PRIORITY = int(os.getenv("PRICE_PRIORITY") or 5000)
BRAND = os.getenv("BRAND") or "YouPI Support"
YOUPI_DB = os.getenv("YOUPI_DB") or ""
BOT_DB = os.getenv("BOT_DB") or str(DATA / "bot.sqlite")
CLAIM_CODE = os.getenv("OWNER_CLAIM_CODE") or ""
API = "https://api.telegram.org/bot" + BOT_TOKEN

KB = json.loads((BASE / "kb.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- db
def db():
    c = sqlite3.connect(BOT_DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def utcnow():
    return datetime.now(timezone.utc)


def iso(dt=None):
    return (dt or utcnow()).isoformat(timespec="seconds")


def ist(dt=None):
    return (dt or utcnow()).astimezone(IST).strftime("%d %b, %I:%M %p")


def parse_ts(s):
    if not s:
        return None
    s = str(s).strip()
    try:
        if s.endswith("Z"):
            return datetime.fromisoformat(s[:-1] + "+00:00")
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%d"):
            try:
                return datetime.strptime(s[: len(f.replace("%f", "000000"))], f).replace(tzinfo=timezone.utc)
            except Exception:
                pass
    return None


def init_db():
    c = db()
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
            tg_id INTEGER PRIMARY KEY,
            username TEXT,
            name TEXT,
            state TEXT DEFAULT 'menu',
            data TEXT DEFAULT '{}',
            category TEXT,
            created_at TEXT,
            last_seen TEXT,
            muted INTEGER DEFAULT 0,
            banned INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS tickets(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER, username TEXT, name TEXT,
            category TEXT, plan TEXT, amount_paise INTEGER, note TEXT,
            status TEXT DEFAULT 'awaiting_payment',
            utr TEXT, proof_file_id TEXT, observation_id TEXT, sms_id TEXT,
            created_at TEXT, updated_at TEXT, paid_at TEXT, delivered_at TEXT,
            owner_note TEXT
        );
        CREATE TABLE IF NOT EXISTS msgs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER, direction TEXT, text TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT, ref TEXT, text TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
        """
    )
    for col, ddl in (("sms_id", "ALTER TABLE tickets ADD COLUMN sms_id TEXT"),):
        try:
            c.execute(f"SELECT {col} FROM tickets LIMIT 1")
        except sqlite3.OperationalError:
            c.execute(ddl)
    c.commit()
    c.close()


def setting(k, v=None):
    c = db()
    try:
        row = c.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
        if v is not None:
            c.execute("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
            c.commit()
        return row["v"] if row else None
    finally:
        c.close()


def upsert_user(tg_id, username=None, name=None):
    c = db()
    try:
        c.execute(
            "INSERT INTO users(tg_id,username,name,created_at,last_seen) VALUES(?,?,?,?,?) "
            "ON CONFLICT(tg_id) DO UPDATE SET last_seen=excluded.last_seen,"
            "username=COALESCE(excluded.username,users.username),name=COALESCE(excluded.name,users.name)",
            (tg_id, username, name, iso(), iso()),
        )
        c.commit()
    finally:
        c.close()


def user(tg_id):
    c = db()
    try:
        r = c.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["data"] = json.loads(d["data"] or "{}")
        return d
    finally:
        c.close()


def set_user(tg_id, **kw):
    if "data" in kw:
        kw["data"] = json.dumps(kw["data"], ensure_ascii=False)
    c = db()
    try:
        sets = ",".join(f"{k}=?" for k in kw)
        c.execute(f"UPDATE users SET {sets} WHERE tg_id=?", (*kw.values(), tg_id))
        c.commit()
    finally:
        c.close()


def log_msg(tg_id, direction, text):
    c = db()
    try:
        c.execute("INSERT INTO msgs(tg_id,direction,text,created_at) VALUES(?,?,?,?)",
                  (tg_id, direction, (text or "")[:4000], iso()))
        c.commit()
    finally:
        c.close()


def event(kind, ref, text):
    c = db()
    try:
        c.execute("INSERT INTO events(kind,ref,text,created_at) VALUES(?,?,?,?)", (kind, str(ref), text, iso()))
        c.commit()
    finally:
        c.close()


def one(sql, args=()):
    c = db()
    try:
        r = c.execute(sql, args).fetchone()
        return dict(r) if r else None
    finally:
        c.close()


def many(sql, args=()):
    c = db()
    try:
        return [dict(r) for r in c.execute(sql, args).fetchall()]
    finally:
        c.close()


def run(sql, args=()):
    c = db()
    try:
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


# ---------------------------------------------------------------- youpi db
def youpi():
    if not YOUPI_DB or not Path(YOUPI_DB).exists():
        return None
    c = sqlite3.connect(YOUPI_DB, timeout=5)
    c.row_factory = sqlite3.Row
    return c


def youpi_lookup(q):
    """Look up a UTR / order id / session id in the YouPI database."""
    q = (q or "").strip()
    if not q:
        return None
    c = youpi()
    if not c:
        return None
    out = {"kind": None, "row": None, "merchant": None}
    try:
        if re.fullmatch(r"[0-9a-fA-F-]{20,}", q):
            r = c.execute("SELECT * FROM payment_sessions WHERE id=? OR order_id=?", (q, q)).fetchone()
            if r:
                out["kind"], out["row"] = "session", dict(r)
        if not out["row"]:
            r = c.execute("SELECT * FROM payment_sessions WHERE order_id=? OR customer_utr=? ORDER BY created_at DESC LIMIT 1", (q, q)).fetchone()
            if r:
                out["kind"], out["row"] = "session", dict(r)
        if not out["row"]:
            r = c.execute("SELECT * FROM payment_observations WHERE bank_reference_number=? ORDER BY ingested_at DESC LIMIT 1", (q,)).fetchone()
            if r:
                out["kind"], out["row"] = "observation", dict(r)
        if out["row"]:
            mid = out["row"].get("merchant_id")
            if mid:
                m = c.execute("SELECT business_name, slug, contact_email FROM merchants WHERE id=?", (mid,)).fetchone()
                if m:
                    out["merchant"] = dict(m)
        return out
    except Exception:
        return out
    finally:
        c.close()


def youpi_merchant(q):
    c = youpi()
    if not c:
        return None
    try:
        q = (q or "").strip()
        r = c.execute(
            "SELECT id,business_name,slug,contact_email,contact_phone,created_at FROM merchants "
            "WHERE contact_email=? OR contact_phone=? OR slug=? LIMIT 1",
            (q, q, q),
        ).fetchone()
        if not r:
            return None
        d = dict(r)
        acc = c.execute("SELECT upi_id,payee_name,is_active FROM payment_receiving_accounts WHERE merchant_id=?", (d["id"],)).fetchall()
        d["accounts"] = [dict(a) for a in acc]
        return d
    except Exception:
        return None
    finally:
        c.close()


def observations_since(minutes=180):
    c = youpi()
    if not c:
        return []
    try:
        rows = c.execute(
            "SELECT * FROM payment_observations ORDER BY ingested_at DESC LIMIT 200"
        ).fetchall()
    except Exception:
        rows = []
    finally:
        c.close()
    cutoff = utcnow() - timedelta(minutes=minutes)
    out = []
    for r in rows:
        d = dict(r)
        t = parse_ts(d.get("ingested_at")) or parse_ts(d.get("observed_at"))
        if t and t >= cutoff:
            out.append(d)
    return out


def last_observation_age():
    c = youpi()
    if not c:
        return None
    try:
        r = c.execute("SELECT ingested_at FROM payment_observations ORDER BY ingested_at DESC LIMIT 1").fetchone()
    except Exception:
        r = None
    finally:
        c.close()
    if not r:
        return None
    t = parse_ts(r["ingested_at"])
    return (utcnow() - t).total_seconds() / 60 if t else None


def find_payment(ticket):
    """Return a matching unattributed bank credit observation for this ticket."""
    used = {t["observation_id"] for t in many("SELECT observation_id FROM tickets WHERE observation_id IS NOT NULL")}
    created = parse_ts(ticket["created_at"]) or utcnow()
    cutoff = created - timedelta(minutes=10)
    for o in observations_since(minutes=60 * 48):
        if o["id"] in used:
            continue
        if int(o.get("amount_paise") or 0) != int(ticket["amount_paise"]):
            continue
        t = parse_ts(o.get("ingested_at")) or parse_ts(o.get("observed_at"))
        if t and t >= cutoff:
            return o
    return None


# ---------------------------------------------------------------- sms (on device)
SMS_LAST = {"at": 0.0, "rows": []}
SMS_ROWMARK = re.compile(r"^Row:\s*\d+\s+", re.M)
AMOUNT_RE = re.compile(r"(?<![\d.])(?:rs\.?|inr|₹)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.I)
CREDIT_RE = re.compile(r"(credited|credit\s+of|received|deposited|deposit\s+of|added\s+to)", re.I)
DEBIT_RE = re.compile(r"(debited|debit\s+of|withdrawn|withdrawal|sent\s+from|paid\s+to|spent)", re.I)

# ---------------------------------------------------------------- gmail imap (cloud/phone)
GMAIL_USER = (os.getenv("GMAIL_USER") or "").strip()
GMAIL_APP_PASSWORD = (os.getenv("GMAIL_APP_PASSWORD") or "").replace(" ", "").strip()
GMAIL_LOOKBACK_DAYS = int(os.getenv("GMAIL_LOOKBACK_DAYS") or 7)
MAIL_LAST = {"at": 0.0, "rows": []}


def gmail_available():
    return bool(GMAIL_USER and GMAIL_APP_PASSWORD)


BANK_DOMAINS = (
    "kotak.bank.in", "kotak.com", "kotakmahindra.com", "kotak811.com",
    "hdfcbank.net", "hdfcbank.com", "icicibank.com", "sbi.co.in", "onlinesbi.sbi",
    "axisbank.com", "yesbank.in", "idfcfirstbank.com", "indusind.com", "rbl.co.in",
    "federalbank.co.in",
)


def _hdr_text(msg, name):
    from email.header import decode_header
    try:
        parts = decode_header(msg.get(name, "") or "")
    except Exception:
        return ""
    return "".join((p.decode(e or "utf-8", "ignore") if isinstance(p, bytes) else p) for p, e in parts)


def _from_domain(frm):
    m = re.search(r"@([A-Za-z0-9.\-]+)", frm or "")
    return (m.group(1) if m else "").lower().strip(".")


def _is_bank_sender(frm, auth):
    dom = _from_domain(frm)
    if not dom:
        return False
    if not any(dom == d or dom.endswith("." + d) for d in BANK_DOMAINS):
        return False
    low_auth = (auth or "").lower()
    if "dkim=fail" in low_auth or "spf=fail" in low_auth:
        return False
    return True


def _body_text(msg, raw_body):
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            if ctype not in ("text/plain", "text/html"):
                continue
            try:
                chunk = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "ignore")
            except Exception:
                continue
            if ctype == "text/html":
                chunk = re.sub(r"<[^>]+>", " ", chunk)
            body += " " + chunk
            if len(body) > 3000:
                break
    else:
        try:
            body = (raw_body or b"").decode("utf-8", "ignore")
        except Exception:
            body = str(raw_body)
        if "<html" in body[:400].lower():
            body = re.sub(r"<[^>]+>", " ", body)
    return re.sub(r"\s+", " ", body).strip()


def parse_bank_email(raw, mid="x"):
    """Return {id,ts,address,body,amounts} for a credit alert, else None."""
    import email, email.utils
    msg = email.message_from_bytes(raw)
    frm = _hdr_text(msg, "From")
    subj = _hdr_text(msg, "Subject")
    auth = _hdr_text(msg, "Authentication-Results")
    if not _is_bank_sender(frm, auth):
        return None
    try:
        ts = email.utils.parsedate_to_datetime(msg.get("Date")).timestamp() * 1000
    except Exception:
        ts = time.time() * 1000
    text = (subj + " " + _body_text(msg, raw))[:2500]
    low = text.lower()
    if DEBIT_RE.search(low) and not CREDIT_RE.search(low):
        return None
    if not CREDIT_RE.search(low):
        return None
    amts = set()
    for m in AMOUNT_RE.finditer(text):
        try:
            amts.add(int(round(float(m.group(1).replace(",", "")) * 100)))
        except Exception:
            pass
    if not amts:
        return None
    return {"id": "gm:" + str(mid), "ts": ts, "address": frm[:120], "body": text[:400], "amounts": amts}


def gmail_credits(days=None):
    """Read recent bank credit emails via Gmail IMAP (read-only)."""
    if not gmail_available():
        return []
    if MAIL_LAST["rows"] and time.time() - MAIL_LAST["at"] < 25:
        return MAIL_LAST["rows"]
    days = days or GMAIL_LOOKBACK_DAYS
    import imaplib, email, email.utils
    rows = []
    M = None
    try:
        M = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        M.login(GMAIL_USER, GMAIL_APP_PASSWORD)
        M.select("INBOX")
        ids = []
        try:
            q = f'"newer_than:{int(days)}d {{credited received deposited}}"'
            typ, data = M.search(None, "X-GM-RAW", q)
            if typ == "OK":
                ids = (data[0] or b"").split()
        except Exception:
            ids = []
        if not ids:
            since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
            typ, data = M.search(None, f"(SINCE {since})")
            ids = (data[0] or b"").split()[-80:]
        ids = ids[-80:]
        for mid in reversed(ids):
            typ, msgd = M.fetch(mid, "(BODY.PEEK[])")
            if typ != "OK" or not msgd:
                continue
            raw = b""
            for part in msgd:
                if isinstance(part, tuple):
                    raw = part[1] or b""
            if not raw:
                continue
            row = parse_bank_email(raw, mid.decode() if isinstance(mid, bytes) else str(mid))
            if row:
                rows.append(row)
        try:
            M.logout()
        except Exception:
            pass
    except Exception as e:
        print(f"[gmail] {e}", flush=True)
        return MAIL_LAST["rows"]
    MAIL_LAST["at"] = time.time()
    MAIL_LAST["rows"] = rows
    return rows


def find_gmail_payment(ticket):
    used = {t.get("sms_id") for t in many("SELECT sms_id FROM tickets WHERE sms_id IS NOT NULL")}
    created = parse_ts(ticket["created_at"]) or utcnow()
    cutoff = (created - timedelta(minutes=10)).timestamp() * 1000
    want = int(ticket["amount_paise"])
    for s in gmail_credits():
        gid = str(s["id"])
        if gid in used:
            continue
        if s["ts"] < cutoff:
            continue
        if want not in s["amounts"]:
            continue
        return {**s, "id": gid}
    return None


def sms_available():
    try:
        r = subprocess.run(["su", "-c", "id"], capture_output=True, text=True, timeout=8)
        return r.returncode == 0 and "uid=0" in (r.stdout or "")
    except Exception:
        return False


def sms_rows(days=3):
    """Read the SMS inbox through root and parse rows (content query, body last)."""
    if SMS_LAST["rows"] and time.time() - SMS_LAST["at"] < 20:
        return SMS_LAST["rows"]
    since_ms = int((time.time() - days * 86400) * 1000)
    cmd = (
        "content query --uri content://sms/inbox "
        "--projection _id,address,date,body --sort \"date DESC\" "
        f"--where \"date>={since_ms}\""
    )
    try:
        r = subprocess.run(["su", "-c", cmd], capture_output=True, text=True, timeout=25)
        out = r.stdout or ""
    except Exception as e:
        print(f"[sms] query failed: {e}", flush=True)
        return []
    rows = []
    for chunk in SMS_ROWMARK.split(out):
        if not chunk.strip():
            continue
        try:
            sid = re.search(r"_id=(\d+)", chunk).group(1)
            addr = re.search(r"address=([^,]*)", chunk).group(1).strip()
            date_s = re.search(r"date=(\d+)", chunk).group(1)
            body = chunk.split("body=", 1)[1].strip() if "body=" in chunk else ""
        except Exception:
            continue
        rows.append({"id": sid, "address": addr, "ts": int(date_s), "body": body})
    SMS_LAST["at"] = time.time()
    SMS_LAST["rows"] = rows
    return rows


def sms_credits(days=3):
    """Bank credit SMS only: root, credit wording, bank-ish sender, no debit wording."""
    out = []
    for r in sms_rows(days):
        body = r["body"]
        if len(body) > 900:
            continue
        low = body.lower()
        if DEBIT_RE.search(low) and not CREDIT_RE.search(low):
            continue
        if not CREDIT_RE.search(low):
            continue
        addr = r["address"].upper()
        bankish = any(k in addr for k in ("KOTAK", "BANK", "UPI", "PAY")) or any(
            k in low for k in ("kotak", "upi", "a/c", "acct", "account", "vpa")
        )
        if not bankish:
            continue
        amts = set()
        for m in AMOUNT_RE.finditer(body):
            try:
                amts.add(int(round(float(m.group(1).replace(",", "")) * 100)))
            except Exception:
                pass
        out.append({**r, "amounts": amts})
    return out


def find_sms_payment(ticket):
    """Exact-amount SMS credit after the ticket was created, claimed once."""
    used = {t["sms_id"] for t in many("SELECT sms_id FROM tickets WHERE sms_id IS NOT NULL")}
    created = parse_ts(ticket["created_at"]) or utcnow()
    cutoff = (created - timedelta(minutes=10)).timestamp() * 1000
    want = int(ticket["amount_paise"])
    for s in sms_credits(days=4):
        if s["id"] in used:
            continue
        if s["ts"] < cutoff:
            continue
        if want not in s["amounts"]:
            continue
        return s
    return None



# ---------------------------------------------------------------- telegram api
class TG:
    def __init__(self):
        self.session = None

    async def start(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=70))

    async def close(self):
        if self.session:
            await self.session.close()

    async def call(self, method, **params):
        for attempt in range(3):
            try:
                async with self.session.post(f"{API}/{method}", json=params) as r:
                    data = await r.json(content_type=None)
                    if data.get("ok"):
                        return data.get("result")
                    desc = data.get("description", "")
                    if r.status == 429:
                        wait = data.get("parameters", {}).get("retry_after", 3)
                        await asyncio.sleep(min(wait, 10))
                        continue
                    if "message is not modified" in desc:
                        return None
                    if "can't parse entities" in desc:
                        params.pop("parse_mode", None)
                        continue
                    print(f"[tg] {method} failed: {desc}", flush=True)
                    return None
            except Exception as e:
                print(f"[tg] {method} error: {e}", flush=True)
                await asyncio.sleep(2)
        return None

    async def send(self, chat_id, text, kb=None, preview=False):
        params = dict(chat_id=chat_id, text=text[:4000], parse_mode="HTML",
                      disable_web_page_preview=not preview)
        if kb:
            params["reply_markup"] = {"inline_keyboard": kb}
        r = await self.call("sendMessage", **params)
        log_msg(chat_id, "out", text)
        return r

    async def send_photo(self, chat_id, png, caption, kb=None):
        form = aiohttp.FormData()
        form.add_field("chat_id", str(chat_id))
        form.add_field("caption", caption[:1000])
        form.add_field("parse_mode", "HTML")
        if kb:
            form.add_field("reply_markup", json.dumps({"inline_keyboard": kb}))
        form.add_field("photo", png, filename="upi-qr.png", content_type="image/png")
        try:
            async with self.session.post(f"{API}/sendPhoto", data=form) as r:
                data = await r.json(content_type=None)
                if not data.get("ok"):
                    print("[tg] sendPhoto failed:", data.get("description"), flush=True)
        except Exception as e:
            print("[tg] sendPhoto error:", e, flush=True)

    async def answer(self, cb_id, text="", alert=False):
        await self.call("answerCallbackQuery", callback_query_id=cb_id, text=text[:180], show_alert=alert)

    async def edit(self, chat_id, message_id, text, kb=None):
        params = dict(chat_id=chat_id, message_id=message_id, text=text[:4000], parse_mode="HTML")
        if kb:
            params["reply_markup"] = {"inline_keyboard": kb}
        await self.call("editMessageText", **params)


TG_BOT = TG()


# ---------------------------------------------------------------- helpers
def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def money(paise):
    return f"₹{paise/100:,.2f}"


def owner_id():
    return int(setting("owner_id") or OWNER_ID or 0)


def is_owner(tg_id):
    o = owner_id()
    return bool(o) and tg_id == o


def classify(text):
    t = (text or "").lower()
    scores = {}
    for key, cat in KB["categories"].items():
        s = 0
        for kw in cat.get("keywords", []):
            if kw in t:
                s += 2 if len(kw) > 5 else 1
        scores[key] = s
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "other"


def extract_id(text):
    m = re.search(r"\b(\d{12})\b", text or "")
    if m:
        return m.group(1)
    m = re.search(r"\b([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b", text or "", re.I)
    return m.group(1) if m else None


def pick_amount(base_rupees):
    used = {t["amount_paise"] for t in many("SELECT amount_paise FROM tickets WHERE status IN ('awaiting_payment','awaiting_verify')")}
    base = base_rupees * 100
    for _ in range(200):
        code = random.randint(1, 99)
        amt = base + code
        if amt not in used:
            return amt
    return base + random.randint(1, 99)


def upi_uri(ticket):
    amt = f"{ticket['amount_paise']/100:.2f}"
    tn = f"YOUPI{ticket['id']}"
    return (f"upi://pay?pa={UPI_ID}&pn={UPI_NAME.replace(' ', '%20')}"
            f"&am={amt}&cu=INR&tn={tn}")


def qr_png(ticket):
    buf = io.BytesIO()
    segno.make(upi_uri(ticket), error="m").save(buf, kind="png", scale=9, border=2)
    return buf.getvalue()


RATE = {}


def rate_ok(tg_id):
    now = time.time()
    q = RATE.setdefault(tg_id, [])
    q[:] = [t for t in q if now - t < 60]
    if len(q) >= 20:
        return False
    q.append(now)
    return True


# ---------------------------------------------------------------- ui
def menu_kb():
    rows = []
    cats = list(KB["categories"].items())
    for i in range(0, len(cats), 2):
        row = [{"text": cats[i][1]["label"][:38], "callback_data": f"cat:{cats[i][0]}"}]
        if i + 1 < len(cats):
            row.append({"text": cats[i + 1][1]["label"][:38], "callback_data": f"cat:{cats[i+1][0]}"})
        rows.append(row)
    rows.append([{"text": "🔎 Payment / order status check", "callback_data": "lookup"}])
    return rows


def plans_kb(tid):
    return [
        [{"text": f"✅ Basic — ₹{PRICE_BASIC:,}", "callback_data": f"plan:basic:{tid}"}],
        [{"text": f"⚡ Priority — ₹{PRICE_PRIORITY:,}", "callback_data": f"plan:priority:{tid}"}],
        [{"text": "🔎 Pehle payment status check karein", "callback_data": "lookup"}],
        [{"text": "◀️ Problem badlein", "callback_data": "menu"}],
    ]


def pay_kb(tid):
    return [
        [{"text": "✅ Payment ho gaya", "callback_data": f"paid:{tid}"}],
        [{"text": "🔙 Plan badlein", "callback_data": f"replan:{tid}"}],
        [{"text": "❌ Cancel", "callback_data": f"cancel:{tid}"}],
    ]


WELCOME = (
    f"👋 <b>{esc(BRAND)}</b>\n\n"
    "Main aapki payment / settlement / integration problem <b>free me diagnose</b> karta hoon.\n"
    "Poora step-by-step solution aur follow-up paid hota hai — pehle main aapko batata hoon ki problem kya hai.\n\n"
    "Apni problem choose karein (ya seedha likh dein) 👇"
)


async def send_menu(chat_id, user_row=None):
    await TG_BOT.send(chat_id, WELCOME, menu_kb())


# ---------------------------------------------------------------- flows
async def start_flow(chat_id, u):
    set_user(chat_id, state="menu", data={})
    await send_menu(chat_id, u)


async def begin_triage(chat_id, category):
    cat = KB["categories"][category]
    set_user(chat_id, state="triage", category=category,
             data={"category": category, "answers": [], "i": 0, "ids": []})
    await TG_BOT.send(
        chat_id,
        f"{cat['label']}\n\n<b>3 chhote sawaal</b> — sirf 1 minute.\n\n"
        f"<b>1/{len(cat['triage'])}</b> {cat['triage'][0]}",
        [[{"text": "⏭ Skip", "callback_data": "tri:skip"}, {"text": "❌ Cancel", "callback_data": "menu"}]],
    )


async def triage_next(chat_id, u, answer=None):
    d = u["data"]
    cat = KB["categories"][d["category"]]
    if answer:
        d["answers"].append(answer[:500])
        found = extract_id(answer)
        if found:
            d["ids"].append(found)
    i = d["i"] + 1
    if i >= len(cat["triage"]):
        d["i"] = i
        set_user(chat_id, data=d)
        await show_diagnosis(chat_id, u, cat, d)
        return
    d["i"] = i
    set_user(chat_id, data=d)
    await TG_BOT.send(
        chat_id,
        f"<b>{i+1}/{len(cat['triage'])}</b> {cat['triage'][i]}",
        [[{"text": "⏭ Skip", "callback_data": "tri:skip"}, {"text": "❌ Cancel", "callback_data": "menu"}]],
    )


async def show_diagnosis(chat_id, u, cat, d):
    answers = d.get("answers", [])
    lookup_block = ""
    # real data lookup if a UTR / order id was given
    for q in (d.get("ids") or [])[-2:]:
        res = youpi_lookup(q)
        if res and res.get("row"):
            row = res["row"]
            if res["kind"] == "session":
                lookup_block += (
                    f"\n\n📊 <b>Live record mila</b> ({esc(q)})\n"
                    f"• Order: <code>{esc(row.get('order_id'))}</code>\n"
                    f"• Amount: {money(int(row.get('amount_paise') or 0))}\n"
                    f"• Status: <b>{esc(row.get('status'))}</b>\n"
                    f"• Banaya: {esc(str(row.get('created_at'))[:16])}\n"
                )
            else:
                lookup_block += (
                    f"\n\n📊 <b>Bank credit record mila</b> ({esc(q)})\n"
                    f"• Amount: {money(int(row.get('amount_paise') or 0))}\n"
                    f"• Source: {esc(row.get('source'))}\n"
                    f"• Attribution: <b>{esc(row.get('attribution_status'))}</b>\n"
                )
    qsum = " · ".join(esc(a) for a in answers[:3]) if answers else esc(d.get("category", ""))
    parts = [
        f"🔍 <b>Free diagnosis</b>\n<i>Aapke jawab:</i> {qsum}{lookup_block}",
        "\n<b>Abhi ye check karein (free):</b>\n" + "\n".join(f"{i+1}. {c}" for i, c in enumerate(cat["free_checks"])),
        "\n<b>Sabse zyada chance isi ka hai:</b>\n" + "\n".join(f"• {c}" for c in cat["likely"]),
        "\n━━━━━━━━━━━━━━━\n"
        "<b>Poora solution</b> — exact steps, settings, code/screenshot + follow-up:\n"
        f"• ✅ <b>Basic — ₹{PRICE_BASIC:,}</b> · complete step-by-step, aap khud apply karein, 48h support\n"
        f"• ⚡ <b>Priority — ₹{PRICE_PRIORITY:,}</b> · same-day, main guided setup karunga + 7 din follow-up"
        "\n\nPayment seedha UPI (Kotak) me aati hai. Plan choose karein 👇",
    ]
    for i, p in enumerate(parts):
        await TG_BOT.send(chat_id, p, plans_kb(0) if i == len(parts) - 1 else None)
    # ticket is created when the user picks a plan
    set_user(chat_id, state="diag", data=d)


async def create_ticket(chat_id, u, plan):
    d = u["data"]
    category = u.get("category") or d.get("category") or "other"
    base = PRICE_BASIC if plan == "basic" else PRICE_PRIORITY
    amount = pick_amount(base)
    tid = run(
        "INSERT INTO tickets(tg_id,username,name,category,plan,amount_paise,note,status,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (chat_id, u.get("username"), u.get("name"), category, plan, amount, f"YOUPI{chat_id}",
         "awaiting_payment", iso(), iso()),
    )
    t = one("SELECT * FROM tickets WHERE id=?", (tid,))
    event("ticket", tid, f"created {category}/{plan} {money(amount)}")
    return t


async def send_payment_request(chat_id, u, plan):
    t = await create_ticket(chat_id, u, plan)
    set_user(chat_id, state="await_pay", data={**u["data"], "tid": t["id"]})
    caption = (
        f"🧾 <b>Ticket #{t['id']} · {plan.title()} plan</b>\n"
        f"💰 Amount: <b>{money(t['amount_paise'])}</b>\n"
        f"🔐 <code>{t['amount_paise']/100:.2f}</code> me jo paise (₹{t['amount_paise']%100:02d}) hain wo <b>verification code</b> hai — bilkul yahi amount bhejein, tabhi payment auto-match hogi.\n\n"
        f"📲 QR scan karein ya UPI ID par bhejein:\n<code>{UPI_ID}</code> ({esc(UPI_NAME)})\n"
        f"📝 Note me likhein: <code>YOUPI{t['id']}</code>\n\n"
        "Payment ke baad neeche <b>✅ Payment ho gaya</b> dabaiye."
    )
    await TG_BOT.send_photo(chat_id, qr_png(t), caption, pay_kb(t["id"]))
    await notify_owner(
        f"🆕 <b>Ticket #{t['id']}</b> — {esc(t.get('name') or 'user')} (@{esc(t.get('username') or '-')})\n"
        f"Plan: {plan} · {money(t['amount_paise'])}\nCategory: {esc(t['category'])}\nPayment request bheji gayi."
    )


async def deliver(t, auto=True, via="auto"):
    kb_cat = KB["categories"].get(t["category"]) or KB["categories"]["other"]
    plan_key = "plan_priority_text" if t["plan"] == "priority" else "plan_basic_text"
    body = kb_cat.get(plan_key) or kb_cat.get("plan_basic_text", "")
    text = (
        f"✅ <b>Payment received</b> — Ticket #{t['id']}\n"
        f"{'Auto-verified' if auto else 'Verified by owner'} · {money(t['amount_paise'])}\n\n"
        f"<b>Aapka solution ({t['plan']} plan)</b>\n{body}\n\n"
        "━━━━━━━━━━━━━━━\n"
        "Agar apply karte waqt kahin atkein to yahan likh dein — main owner tak pahuncha dunga aur same ticket par reply milega."
        " Screenshot/error bhejna sabse fast hota hai."
    )
    await TG_BOT.send(t["tg_id"], text)
    run("UPDATE tickets SET status='delivered', paid_at=COALESCE(paid_at,?), delivered_at=?, updated_at=?, owner_note=? WHERE id=?",
        (iso(), iso(), iso(), via, t["id"]))
    set_user(t["tg_id"], state="delivered")
    event("delivered", t["id"], via)
    await notify_owner(
        f"💰 <b>Ticket #{t['id']} delivered</b> ({via}) — {money(t['amount_paise'])}\n"
        f"{esc(t.get('name') or '')} @{esc(t.get('username') or '-')} · {t['category']}/{t['plan']}"
    )


async def notify_owner(text, kb=None):
    o = owner_id()
    if o:
        await TG_BOT.send(o, text, kb)


async def notify_pending(t, reason):
    o = owner_id()
    if not o:
        return
    await TG_BOT.send(
        o,
        f"⏳ <b>Payment verify karna hai</b> — Ticket #{t['id']}\n"
        f"User: {esc(t.get('name') or '')} @{esc(t.get('username') or '-')} · <code>{t['tg_id']}</code>\n"
        f"Plan: {t['plan']} · {money(t['amount_paise'])}\n"
        f"UTR: <code>{esc(t.get('utr') or '-')}</code>\n{esc(reason)}",
        [[{"text": "✅ Approve", "callback_data": f"own_ok:{t['id']}"},
          {"text": "❌ Reject", "callback_data": f"own_no:{t['id']}"}]],
    )


async def handle_proof(chat_id, u, text=None, photo=None):
    tid = (u["data"] or {}).get("tid")
    t = one("SELECT * FROM tickets WHERE id=?", (tid,)) if tid else None
    if not t:
        await TG_BOT.send(chat_id, "Ticket nahi mila. /start se dobara shuru karein.")
        return
    utr = None
    if text:
        m = re.search(r"\b(\d{10,16})\b", text)
        utr = m.group(1) if m else None
    if utr:
        run("UPDATE tickets SET utr=?, updated_at=? WHERE id=?", (utr, iso(), t["id"]))
        t = one("SELECT * FROM tickets WHERE id=?", (t["id"],))
    if photo:
        run("UPDATE tickets SET proof_file_id=?, updated_at=? WHERE id=?", (photo, iso(), t["id"]))
    # 1) on-device bank SMS (instant, no service needed)
    s = await asyncio.to_thread(find_sms_payment, t)
    if s:
        run("UPDATE tickets SET sms_id=?, updated_at=? WHERE id=?", (s["id"], iso(), t["id"]))
        await TG_BOT.send(chat_id, "✅ Payment auto-verify ho gayi (bank SMS match), ek second…")
        await deliver(one("SELECT * FROM tickets WHERE id=?", (t["id"],)), auto=True, via="bank-sms")
        return
    # 2) Gmail credit email (works on cloud too)
    g = await asyncio.to_thread(find_gmail_payment, t)
    if g:
        run("UPDATE tickets SET sms_id=?, updated_at=? WHERE id=?", (g["id"], iso(), t["id"]))
        await TG_BOT.send(chat_id, "✅ Payment auto-verify ho gayi (bank email match), ek second…")
        await deliver(one("SELECT * FROM tickets WHERE id=?", (t["id"],)), auto=True, via="gmail")
        return
    # 3) YouPI payment observation engine
    obs = find_payment(t)
    if obs:
        run("UPDATE tickets SET observation_id=?, updated_at=? WHERE id=?", (obs["id"], iso(), t["id"]))
        await TG_BOT.send(chat_id, "✅ Payment auto-verify ho gayi, ek second…")
        await deliver(one("SELECT * FROM tickets WHERE id=?", (t["id"],)), auto=True, via="sms-match")
        return
    run("UPDATE tickets SET status='awaiting_verify', updated_at=? WHERE id=?", (iso(), t["id"]))
    set_user(chat_id, state="await_verify", data={**u["data"], "tid": t["id"]})
    await TG_BOT.send(
        chat_id,
        "🙏 Note kar liya. Verification chalu hai (usually 1-10 min).\n\n"
        "Bank ka credit SMS aate hi bot khud match kar leta hai aur solution turant aa jayega. "
        "Warna owner ko alert chala gaya hai — approve hote hi solution bhej diya jayega.\n\n"
        "Tab tak aap <code>/status</code> se dekh sakte hain.",
    )
    await notify_pending(one("SELECT * FROM tickets WHERE id=?", (t["id"],)), "Customer ne payment done bola.")


async def status_cmd(chat_id):
    t = one("SELECT * FROM tickets WHERE tg_id=? ORDER BY id DESC LIMIT 1", (chat_id,))
    if not t:
        await TG_BOT.send(chat_id, "Abhi koi ticket nahi hai. /start se problem batayein.")
        return
    await TG_BOT.send(
        chat_id,
        f"🎫 <b>Ticket #{t['id']}</b>\nStatus: <b>{t['status']}</b>\n"
        f"Plan: {t['plan']} · {money(t['amount_paise'])}\nBanaya: {ist(parse_ts(t['created_at']))}",
    )


# ---------------------------------------------------------------- public handler
async def handle_message(msg):
    chat_id = msg["chat"]["id"]
    frm = msg.get("from", {})
    text = msg.get("text") or msg.get("caption") or ""
    tg_id = frm.get("id", chat_id)
    if chat_id != tg_id:  # ignore groups
        return
    upsert_user(tg_id, frm.get("username"), " ".join(filter(None, [frm.get("first_name"), frm.get("last_name")])))
    u = user(tg_id)
    if u["banned"]:
        return
    if not rate_ok(tg_id):
        return
    log_msg(tg_id, "in", text or "[media]")

    if is_owner(tg_id) and text.startswith("/"):
        await owner_command(tg_id, text)
        return

    if text.startswith("/start"):
        parts = text.split(maxsplit=1)
        if len(parts) > 1 and CLAIM_CODE and parts[1].strip() == CLAIM_CODE and not owner_id():
            setting("owner_id", tg_id)
            await TG_BOT.send(tg_id, "✅ Aap owner ban gaye. Commands: /stats /pending /approve /reject /say /broadcast /pause /resume")
            return
        await start_flow(tg_id, u)
        return

    if text in ("/status", "/ticket"):
        await status_cmd(tg_id)
        return
    if text == "/cancel":
        await start_flow(tg_id, u)
        return
    if text in ("/human", "/owner", "/admin"):
        await human_handoff(tg_id, u, text)
        return
    if setting("paused") == "1":
        if time.time() - float(setting("paused_at") or 0) > 1800:
            setting("paused_at", time.time())
            await TG_BOT.send(tg_id, "Support team abhi offline hai. Aap apna message chhod dein — next working window me reply milega.")
        return

    state = u["state"]

    if msg.get("photo"):
        if state in ("await_pay", "await_verify"):
            await handle_proof(tg_id, u, photo=msg["photo"][-1]["file_id"])
        else:
            await TG_BOT.send(tg_id, "Screenshot mil gaya. Pehle problem batayein — /start")
        return

    if text.startswith("/"):
        await TG_BOT.send(tg_id, "Command samajh nahi aaya. /start se menu kholein.")
        return

    # OTP / card safety
    if re.search(r"\b(otp|pin|cvv|card number)\b", text.lower()) and re.search(r"\d{4,}", text):
        await TG_BOT.send(tg_id, "⚠️ Kripya OTP, PIN, CVV ya card number yahan <b>kabhi</b> na bhejein. Main aapse ye kabhi nahi maangunga.")
        return

    if state == "await_verify":
        await handle_proof(tg_id, u, text=text)
        return

    if state == "await_pay":
        looks_paid = bool(re.search(r"\b\d{10,16}\b", text)) or bool(
            re.search(r"\b(utr|paid|pay kar diya|payment ho gaya|ho gaya|done)\b", text.lower())
        )
        if looks_paid:
            await handle_proof(tg_id, u, text=text)
            return
        d = u["data"] or {}
        tid = d.get("tid")
        t = one("SELECT * FROM tickets WHERE id=?", (tid,)) if tid else None
        if t:
            await TG_BOT.send(
                tg_id,
                f"Ticket #{t['id']} abhi payment ka wait kar raha hai — amount <b>{money(t['amount_paise'])}</b> "
                f"(paise wala code zaroori hai).\n\nUPI: <code>{UPI_ID}</code>\n"
                "Payment ke baad yahan UTR likh dein ya neeche ✅ dabaiye.",
                pay_kb(t["id"]),
            )
        return

    if state == "lookup":
        res = youpi_lookup(text)
        if not res or not res.get("row"):
            await TG_BOT.send(tg_id, "❌ Is ID ka record nahi mila. UTR 12 digit ka hota hai — screenshot ho to bhej dein.")
            return
        row = res["row"]
        if res["kind"] == "session":
            await TG_BOT.send(
                tg_id,
                f"📊 <b>Live status</b>\nOrder: <code>{esc(row.get('order_id'))}</code>\n"
                f"Amount: {money(int(row.get('amount_paise') or 0))}\nStatus: <b>{esc(row.get('status'))}</b>\n"
                f"Created: {esc(str(row.get('created_at'))[:16])}\n"
                f"Merchant: {esc((res.get('merchant') or {}).get('business_name') or '-')}",
            )
        else:
            await TG_BOT.send(
                tg_id,
                f"📊 <b>Bank credit mila</b>\nAmount: {money(int(row.get('amount_paise') or 0))}\n"
                f"Source: {esc(row.get('source'))}\nStatus: <b>{esc(row.get('attribution_status'))}</b>\n"
                f"Time: {esc(str(row.get('ingested_at'))[:16])}",
            )
        set_user(tg_id, state="menu")
        return

    if state == "triage":
        await triage_next(tg_id, u, text)
        return

    if state == "diag":
        # free text while on pricing -> treat as more detail, re-diagnose
        d = u["data"]
        d.setdefault("answers", []).append(text[:500])
        set_user(tg_id, data=d)
        await TG_BOT.send(tg_id, "Note kar liya. Neeche se plan choose karein — ya problem badalne ke liye /start 👇",
                          plans_kb(0))
        return

    # free description -> auto classify and start triage
    cat = classify(text)
    set_user(tg_id, category=cat, data={"category": cat, "answers": [text[:800]], "i": 0, "ids": [x for x in [extract_id(text)] if x]})
    await TG_BOT.send(tg_id, f"Samajh gaya 👍 <b>{esc(KB['categories'][cat]['label'])}</b> lag raha hai.")
    await TG_BOT.send(
        tg_id,
        f"<b>1/{len(KB['categories'][cat]['triage'])}</b> {KB['categories'][cat]['triage'][0]}",
        [[{"text": "⏭ Skip", "callback_data": "tri:skip"}, {"text": "❌ Cancel", "callback_data": "menu"}]],
    )
    set_user(tg_id, state="triage")


async def human_handoff(tg_id, u, text):
    run("INSERT INTO tickets(tg_id,username,name,category,plan,amount_paise,note,status,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (tg_id, u.get("username"), u.get("name"), u.get("category") or "other", "human", 0, "human", "human", iso(), iso()))
    await TG_BOT.send(tg_id, "✅ Owner ko bhej diya hai. Wo khud reply karenge — thoda wait karein.")
    await notify_owner(f"🙋 <b>Human support request</b> @{esc(u.get('username') or '-')} <code>{tg_id}</code>\n{esc(text)}")
    set_user(tg_id, state="human")


# ---------------------------------------------------------------- callbacks
async def handle_callback(cb):
    tg_id = cb["from"]["id"]
    data = cb.get("data") or ""
    chat_id = cb["message"]["chat"]["id"]
    mid = cb["message"]["message_id"]
    upsert_user(tg_id, cb["from"].get("username"), cb["from"].get("first_name"))
    u = user(tg_id)
    await TG_BOT.answer(cb["id"])

    if data == "menu":
        await TG_BOT.edit(chat_id, mid, "Menu:\n\nApni problem choose karein 👇", menu_kb())
        set_user(tg_id, state="menu")
        return

    if data.startswith("cat:"):
        await begin_triage(tg_id, data.split(":", 1)[1])
        return

    if data == "tri:skip":
        if u["state"] == "triage":
            await triage_next(tg_id, u, None)
        return

    if data == "lookup":
        set_user(tg_id, state="lookup", data={})
        await TG_BOT.send(chat_id, "Order ID / UTR / payment ID bhej dein — main system se live status nikal dunga.")
        return

    if data.startswith("plan:"):
        _, plan, _tid = data.split(":")
        await send_payment_request(tg_id, u, plan)
        return

    if data.startswith("replan:"):
        await TG_BOT.edit(chat_id, mid, "Plan choose karein 👇", plans_kb(0))
        return

    if data.startswith("cancel:"):
        tid = int(data.split(":")[1])
        run("UPDATE tickets SET status='cancelled', updated_at=? WHERE id=? AND status='awaiting_payment'", (iso(), tid))
        await TG_BOT.send(chat_id, "Ticket cancel ho gaya. /start se dobara shuru kar sakte hain.")
        return

    if data.startswith("paid:"):
        tid = int(data.split(":")[1])
        t = one("SELECT * FROM tickets WHERE id=?", (tid,))
        if not t:
            return
        if t["status"] == "delivered":
            await TG_BOT.send(chat_id, "Ye ticket already delivered hai ✅")
            return
        set_user(tg_id, state="await_verify", data={**(u["data"] or {}), "tid": tid})
        await TG_BOT.send(
            chat_id,
            "Payment ki <b>UTR / reference number</b> (12 digit) bhej dein, ya screenshot bhejein.\n\n"
            "Auto-match ho gaya to solution turant aa jayega.",
        )
        return

    if data.startswith("own_ok:") and is_owner(tg_id):
        tid = int(data.split(":")[1])
        t = one("SELECT * FROM tickets WHERE id=?", (tid,))
        if not t:
            return
        await TG_BOT.edit(chat_id, mid, f"✅ Ticket #{tid} approve kiya — solution bhej diya.")
        await deliver(t, auto=False, via="owner")
        return

    if data.startswith("own_no:") and is_owner(tg_id):
        tid = int(data.split(":")[1])
        run("UPDATE tickets SET status='rejected', updated_at=? WHERE id=?", (iso(), tid))
        t = one("SELECT * FROM tickets WHERE id=?", (tid,))
        if t:
            await TG_BOT.send(t["tg_id"], "❌ Payment verify nahi ho payi. Owner se baat karein ya /start se dobara try karein.")
        await TG_BOT.edit(chat_id, mid, f"❌ Ticket #{tid} reject.")
        return


# ---------------------------------------------------------------- owner commands
OWNER_HELP = (
    "<b>Owner commands</b>\n"
    "/stats — aaj ka summary\n"
    "/pending — verify pending payments\n"
    "/approve &lt;ticket&gt; — payment ok, solution bhejo\n"
    "/reject &lt;ticket&gt; — reject\n"
    "/say &lt;ticket&gt; &lt;text&gt; — user ko message\n"
    "/broadcast &lt;text&gt; — sab users ko\n"
    "/pause — bot band (naye msgs ignore)\n"
    "/resume — bot chalu\n"
    "/lookup &lt;order/utr&gt; — YouPI DB se status\n"
    "/sms — last bank credit SMS jo bot padh raha hai\n"
    "/kb &lt;category&gt; — category ka text\n"
    "/id — aapki id"
)


async def owner_command(tg_id, text):
    parts = text.split(maxsplit=2)
    cmd = parts[0].lstrip("/").split("@")[0]
    arg = parts[1] if len(parts) > 1 else ""
    rest = parts[2] if len(parts) > 2 else ""

    if cmd in ("start", "help", "menu"):
        await TG_BOT.send(tg_id, OWNER_HELP)
        return

    if cmd == "id":
        await TG_BOT.send(tg_id, f"Your id: <code>{tg_id}</code>")
        return

    if cmd == "stats":
        today = utcnow().strftime("%Y-%m-%d")
        tickets = many("SELECT * FROM tickets WHERE substr(created_at,1,10)>=?", (today,))
        paid = [t for t in tickets if t["status"] in ("delivered",)]
        rev = sum(int(t["amount_paise"] or 0) for t in paid)
        users_n = one("SELECT COUNT(*) c FROM users WHERE substr(last_seen,1,10)>=?", (today,))["c"]
        last_obs = last_observation_age()
        obs_txt = f"{last_obs:.0f} min pehle" if last_obs is not None else "koi observation nahi"
        sms_ok = await asyncio.to_thread(sms_available)
        g_ok = gmail_available()
        await TG_BOT.send(
            tg_id,
            f"📊 <b>Aaj</b>\n"
            f"• Naye/active users: {users_n}\n"
            f"• Tickets: {len(tickets)} · Paid: {len(paid)}\n"
            f"• Revenue: <b>{money(rev)}</b>\n"
            f"• Pending verify: {one('SELECT COUNT(*) c FROM tickets WHERE status=\"awaiting_verify\"')['c']}\n"
            f"• Auto-verify (SMS/root): {'READY ✅' if sms_ok else 'off'}\n"
            f"• Auto-verify (Gmail email): {'READY ✅' if g_ok else 'set GMAIL_APP_PASSWORD'}\n"
            f"• YouPI observer: {obs_txt}\n"
            f"• Bot: {'PAUSED' if setting('paused')=='1' else 'LIVE'}",
        )
        return

    if cmd == "pending":
        rows = many("SELECT * FROM tickets WHERE status='awaiting_verify' ORDER BY id DESC LIMIT 20")
        if not rows:
            await TG_BOT.send(tg_id, "Koi pending payment nahi 👍")
            return
        for t in rows:
            await TG_BOT.send(
                tg_id,
                f"#{t['id']} · {money(t['amount_paise'])} · {t['plan']}\n"
                f"{esc(t.get('name') or '')} @{esc(t.get('username') or '-')} · UTR <code>{esc(t.get('utr') or '-')}</code>\n"
                f"{ist(parse_ts(t['created_at']))}",
                [[{"text": "✅ Approve", "callback_data": f"own_ok:{t['id']}"},
                  {"text": "❌ Reject", "callback_data": f"own_no:{t['id']}"}]],
            )
        return

    if cmd in ("approve", "approve_payment"):
        if not arg.isdigit():
            await TG_BOT.send(tg_id, "Usage: /approve 12")
            return
        t = one("SELECT * FROM tickets WHERE id=?", (int(arg),))
        if not t:
            await TG_BOT.send(tg_id, "Ticket nahi mila.")
            return
        await deliver(t, auto=False, via="owner-cmd")
        await TG_BOT.send(tg_id, f"✅ Ticket #{t['id']} delivered.")
        return

    if cmd == "reject":
        t = one("SELECT * FROM tickets WHERE id=?", (int(arg),)) if arg.isdigit() else None
        if not t:
            await TG_BOT.send(tg_id, "Usage: /reject 12")
            return
        run("UPDATE tickets SET status='rejected', updated_at=? WHERE id=?", (iso(), t["id"]))
        await TG_BOT.send(t["tg_id"], "❌ Payment verify nahi ho payi. Owner se baat karein.")
        await TG_BOT.send(tg_id, f"Rejected #{t['id']}.")
        return

    if cmd in ("say", "r", "reply"):
        if not arg.isdigit():
            await TG_BOT.send(tg_id, "Usage: /say 12 aapka message")
            return
        t = one("SELECT * FROM tickets WHERE id=?", (int(arg),))
        if not t:
            await TG_BOT.send(tg_id, "Ticket nahi mila.")
            return
        await TG_BOT.send(t["tg_id"], f"👨‍💻 <b>Owner reply</b> (Ticket #{t['id']}):\n{esc(rest) or '(khaali)'}")
        await TG_BOT.send(tg_id, "Bhej diya.")
        return

    if cmd == "broadcast":
        if not rest:
            await TG_BOT.send(tg_id, "Usage: /broadcast message")
            return
        rows = many("SELECT DISTINCT tg_id FROM users WHERE banned=0")
        ok = 0
        for r in rows:
            await TG_BOT.send(r["tg_id"], f"📢 {esc(rest)}")
            ok += 1
            if ok % 25 == 0:
                await asyncio.sleep(1)
        await TG_BOT.send(tg_id, f"Broadcast {ok} users ko chala.")
        return

    if cmd == "pause":
        setting("paused", "1")
        setting("paused_at", time.time())
        await TG_BOT.send(tg_id, "⏸ Bot paused.")
        return

    if cmd == "resume":
        setting("paused", "0")
        await TG_BOT.send(tg_id, "▶️ Bot live.")
        return

    if cmd == "lookup":
        res = youpi_lookup(arg or rest)
        if not res or not res.get("row"):
            await TG_BOT.send(tg_id, "Kuch nahi mila.")
            return
        await TG_BOT.send(tg_id, f"<code>{esc(json.dumps(res['row'], default=str, indent=1)[:3500])}</code>")
        return

    if cmd == "sms":
        ok = await asyncio.to_thread(sms_available)
        if not ok:
            await TG_BOT.send(tg_id, "❌ Root nahi mila — SMS auto-verify band hai (owner approve se chalega).")
            return
        credits = await asyncio.to_thread(sms_credits, 7)
        if not credits:
            await TG_BOT.send(tg_id, "✅ Root ready. Pichhle 7 din me koi bank credit SMS nahi mila (normal — abhi koi payment nahi aayi).\n\nJaise hi paisa aayega, SMS match karke solution khud chala jayega.")
            return
        lines = []
        for c in credits[:8]:
            amts = ", ".join(f"₹{a/100:.2f}" for a in sorted(c["amounts"])) or "-"
            ts = datetime.fromtimestamp(c["ts"] / 1000, IST).strftime("%d %b %I:%M %p")
            lines.append(f"• {ts} · <code>{esc(c['address'])}</code> · {amts}\n  {esc(c['body'][:110])}")
        await TG_BOT.send(tg_id, "<b>Bank credit SMS (parsed)</b>\n\n" + "\n".join(lines)[:3800])
        return

    if cmd == "kb":
        cat = KB["categories"].get(arg)
        if not cat:
            await TG_BOT.send(tg_id, "Categories: " + ", ".join(KB["categories"].keys()))
            return
        body = "\n\n".join(
            [f"<b>{esc(cat['label'])}</b>",
             "<b>Free checks</b>\n" + "\n".join(f"• {x}" for x in cat["free_checks"]),
             "<b>Likely causes</b>\n" + "\n".join(f"• {x}" for x in cat["likely"]),
             "<b>Basic plan</b>\n" + cat.get("plan_basic_text", "")]
        )
        await TG_BOT.send(tg_id, body[:3900])
        return

    await TG_BOT.send(tg_id, OWNER_HELP)


# ---------------------------------------------------------------- loops
async def poll_loop():
    offset = int(setting("offset") or 0)
    while True:
        try:
            async with TG_BOT.session.post(
                f"{API}/getUpdates",
                json=dict(offset=offset, timeout=50,
                          allowed_updates=["message", "callback_query"]),
                timeout=aiohttp.ClientTimeout(total=70),
            ) as r:
                data = await r.json(content_type=None)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[poll] {e}", flush=True)
            await asyncio.sleep(3)
            continue
        if not data.get("ok"):
            print("[poll] not ok:", data.get("description"), flush=True)
            await asyncio.sleep(3)
            continue
        for upd in data.get("result", []):
            offset = upd["update_id"] + 1
            setting("offset", offset)
            try:
                if "message" in upd:
                    await handle_message(upd["message"])
                elif "callback_query" in upd:
                    await handle_callback(upd["callback_query"])
            except Exception as e:
                print(f"[handler] {e}", flush=True)
                import traceback
                traceback.print_exc()


async def health_server():
    """Tiny HTTP server so cloud hosts see the process as healthy."""
    port = int(os.getenv("PORT") or os.getenv("HEALTH_PORT") or 0)
    if not port:
        return
    from aiohttp import web
    async def ok(_):
        return web.json_response({"ok": True, "bot": setting("bot_username"), "ts": iso()})
    app = web.Application()
    app.router.add_get("/", ok)
    app.router.add_get("/health", ok)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"[health] listening on :{port}", flush=True)
    while True:
        await asyncio.sleep(3600)


async def verify_loop():
    while True:
        await asyncio.sleep(45)
        try:
            rows = many("SELECT * FROM tickets WHERE status='awaiting_verify' ORDER BY id LIMIT 20")
            for t in rows:
                s = await asyncio.to_thread(find_sms_payment, t)
                if s:
                    run("UPDATE tickets SET sms_id=?, updated_at=? WHERE id=?", (s["id"], iso(), t["id"]))
                    await deliver(one("SELECT * FROM tickets WHERE id=?", (t["id"],)), auto=True, via="bank-sms")
                    continue
                g = await asyncio.to_thread(find_gmail_payment, t)
                if g:
                    run("UPDATE tickets SET sms_id=?, updated_at=? WHERE id=?", (g["id"], iso(), t["id"]))
                    await deliver(one("SELECT * FROM tickets WHERE id=?", (t["id"],)), auto=True, via="gmail")
                    continue
                obs = find_payment(t)
                if obs:
                    run("UPDATE tickets SET observation_id=?, updated_at=? WHERE id=?", (obs["id"], iso(), t["id"]))
                    await deliver(one("SELECT * FROM tickets WHERE id=?", (t["id"],)), auto=True, via="sms-match")
        except Exception as e:
            print("[verify]", e, flush=True)


async def main():
    if not BOT_TOKEN:
        print("ERROR: TELEGRAM_BOT_TOKEN missing in .env", flush=True)
        sys.exit(1)
    init_db()
    if not owner_id() and CLAIM_CODE:
        print(f"Owner claim code: {CLAIM_CODE}", flush=True)
    me = None
    await TG_BOT.start()
    me = await TG_BOT.call("getMe")
    print(f"[bot] @{(me or {}).get('username')} started", flush=True)
    if me:
        setting("bot_username", me.get("username"))
    try:
        await asyncio.gather(poll_loop(), verify_loop(), health_server())
    finally:
        await TG_BOT.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
