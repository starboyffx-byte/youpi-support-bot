# YouPI Telegram Support Bot

Auto-reply support bot for YouPI / SkillCraft payments. It talks to a customer,
gives a **free half-diagnosis**, then charges **₹2,000 (Basic)** or
**₹5,000 (Priority)** straight to your Kotak UPI and delivers the **full
solution** automatically after the payment is confirmed.

Bot: **@youpi_support_bot**

---

## How the flow works

1. Customer opens the bot → sees the problem menu (or just types the problem;
   keywords auto-detect the category).
2. Bot asks 3 short triage questions.
3. Bot gives **free diagnosis**: what to check right now + the most likely
   causes. If the customer pasted an Order ID / UTR / payment ID, the bot pulls
   the **live record from the YouPI database** into that diagnosis.
4. Bot shows the two paid plans. On a plan tap it creates a ticket with a
   **unique paise amount** (e.g. ₹2,000.37) and sends a **UPI QR** for
   `8789221890@kotakbank` (Vicky Kumar Das) with the amount already filled in.
5. Customer pays → taps **✅ Payment ho gaya** → sends UTR or screenshot.
6. **Auto-verify**: the bot looks for a matching bank credit in
   `payment_observations` (same amount, after the ticket was created, not
   already used). Match → solution delivered instantly.
   No match → the owner gets an **Approve / Reject** card in Telegram.
7. On approval the customer gets the full step-by-step solution for their
   category and plan.

## Cloud (phone off) — see README_CLOUD.md

The same bot runs on any small always-on host (Render free + keep-alive ping).
In the cloud it verifies payments by reading **Kotak credit emails** from Gmail
IMAP (`GMAIL_USER` + `GMAIL_APP_PASSWORD`), so nothing depends on this phone.

## Two ways payment gets confirmed

| Path | Needs | Speed |
|---|---|---|
| **Kotak credit email → Gmail IMAP** (cloud path) | `GMAIL_USER` + app password | instant |
| **Bank SMS on this phone** (phone path) | root (already there) — bot reads the SMS inbox via `su` | instant |
| YouPI `payment_observations` | YouPI `sms-observer` running | instant |
| Owner tap | nothing — just tap ✅ in the Telegram card | seconds |

The SMS matcher only accepts messages that (a) come from a Kotak/bank/UPI sender,
(b) contain credit wording (`credited`, `received`, `deposited`), (c) contain no
debit wording, and (d) contain the ticket's **exact paise amount**. A credit is
used once (`tickets.sms_id` / `tickets.observation_id`), so it can never unlock
two tickets. Owner `/sms` shows exactly what the bot parsed.

## Owner commands (send from your own Telegram account)

```
/stats            today's users, tickets, revenue, pending, bot state
/pending          payments waiting for verification (with Approve/Reject)
/approve 12       mark ticket 12 paid and deliver the solution
/reject 12        reject ticket 12
/say 12 <text>    send a message to ticket 12's customer
/broadcast <text> message every user
/pause            stop answering new messages
/resume           start answering again
/lookup <q>       search the YouPI DB by order id / UTR / merchant
/sms              what the bank-SMS auto-verify currently sees
/kb <category>    show the knowledge base entry
/id               your Telegram id
```

## Files

| File | What |
|---|---|
| `bot.py` | the bot (long polling, no webhook, no open ports) |
| `kb.json` | Hinglish knowledge base: 6 categories, triage, free checks, paid plans |
| `.env` | token, UPI, prices, DB paths (chmod 600) |
| `mcp_server.py` | MCP server so an AI agent can read chats / send / approve |
| `start.sh` `stop.sh` `status.sh` | service control |
| `data/bot.sqlite` | users, tickets, messages, events |
| `logs/bot.log` | runtime log |

## Run

```bash
cd ~/projects/youpi-telegram-bot
./start.sh          # background (setsid + nohup + wake lock)
./status.sh         # running? + log tail
./stop.sh
```

## MCP server (optional, for the agent)

Add to any MCP client (opencode.json / claude config):

```json
{
  "mcp": {
    "youpi-telegram": {
      "type": "local",
      "command": ["python3", "/data/user/0/ai.antigem/files/home/projects/youpi-telegram-bot/mcp_server.py"],
      "enabled": true
    }
  }
}
```

Tools: `tg_status`, `tg_conversations`, `tg_transcript`, `tg_send`,
`tg_pending_payments`, `tg_approve`, `tg_reject`, `tg_stats`, `youpi_lookup`,
`kb_get`.

## Editing the answers

All customer-facing text lives in `kb.json` — edit a category's
`free_checks`, `likely`, `plan_basic_text` or `plan_priority_text` and restart.
Prices and UPI id are in `.env`.

## Notes

- The bot only answers **private chats**; groups are ignored.
- OTP / PIN / CVV / card numbers are refused automatically.
- Rate limit: 20 messages per minute per user.
- The unique paise suffix is the verification code; it is never reused while a
  ticket is open.
