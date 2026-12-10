# Cloud deploy (phone off bhi chalega)

Ye bot **long-polling** Telegram bot hai — isko kisi aise server par chalana hai
jo 24x7 on rahe.

## Sabse easy (GitHub se deploy)

1. Is repo ko GitHub par push karo (private).
2. **Koyeb / Railway / Render Background Worker / Fly.io** me "Deploy from GitHub" chuno.
   - Dockerfile hai, ya `python -u bot.py`.
   - Worker type chuno (web nahi). Agar web service lena pade to `PORT=8080` set karo (bot health endpoint de dega).
3. Environment variables set karo:
   - `TELEGRAM_BOT_TOKEN` = BotFather token
   - `OWNER_TG_ID` = aapki Telegram numeric id (1338279885)
   - `UPI_ID` = 8789221890@kotakbank
   - `UPI_NAME` = Vicky Kumar Das
   - `GMAIL_USER` = starboyffx@gmail.com
   - `GMAIL_APP_PASSWORD` = Gmail ka 16-char App Password (2FA on karke banao)
   - `PRICE_BASIC` = 2000
   - `PRICE_PRIORITY` = 5000

## Gmail app password (auto payment verify)
Kotak credit alert email `starboyffx@gmail.com` par aata hai — bot IMAP se padhta hai.
1. Google Account → Security → 2-Step Verification ON.
2. App passwords → "Mail" ke liye password banao.
3. Wo 16 char `GMAIL_APP_PASSWORD` me daalo.

Iske baad payment aate hi (email match + exact paise amount) solution khud deliver ho jayega, phone off ho tab bhi.

## Important
- Free web services sleep kar sakti hain (polling bot ko worker chahiye). Koyeb free worker / Fly / chhota VPS best hai.
- `.env` kabhi GitHub par mat daalna (gitignore me hai).
