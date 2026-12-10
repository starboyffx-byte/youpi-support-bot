# Cloud deploy — phone off hone par bhi bot chalta rahega

Ye bot **long-polling** Telegram bot hai (koi webhook/port forward nahi chahiye).
24x7 chalane ke liye ise kisi server par rakhte hain.

Repo: `github.com/starboyffx-byte/youpi-support-bot` (private)

---

## Plan: Render (free, card nahi) + GitHub Actions keep-alive

Render ka free web service 15 min bina traffic ke so jata hai. Isliye
`.github/workflows/keepalive.yml` har 10 min me `/health` ko ping karta hai —
service jagti rehti hai, bot chalta rehta hai.

### 1. Render account
1. https://dashboard.render.com/register → **GitHub** se sign in.
2. **New +** → **Web Service** → repo `youpi-support-bot` chuno.
3. Settings:
   - Name: `youpi-support-bot`
   - Region: Singapore (ya Frankfurt)
   - Runtime: **Docker** (repo me Dockerfile hai)
   - Instance: **Free**
   - Health Check Path: `/health`
4. **Environment** me ye daalo:

| Key | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | BotFather token |
| `OWNER_TG_ID` | `1338279885` |
| `OWNER_CLAIM_CODE` | `741952` |
| `UPI_ID` | `8789221890@kotakbank` |
| `UPI_NAME` | `Vicky Kumar Das` |
| `PRICE_BASIC` | `2000` |
| `PRICE_PRIORITY` | `5000` |
| `GMAIL_USER` | `starboyffx@gmail.com` |
| `GMAIL_APP_PASSWORD` | 16-char app password (neeche) |
| `BOT_DB` | `/data/bot.sqlite` |

5. **Create Web Service** → deploy hone do (2-4 min).
6. URL milega jaise `https://youpi-support-bot.onrender.com`.

### 2. Keep-alive (taaki so na jaye)
GitHub repo → Settings → Secrets and variables → Actions → **New repository secret**
- Name: `HEALTH_URL`
- Value: `https://youpi-support-bot.onrender.com`

Workflow har 10 min me ping karega. (Manual test: Actions → keepalive → Run workflow)

### 3. Gmail app password (auto payment verify)
Kotak ke credit alerts `bankalerts@kotak.bank.in` se aate hain (debit alerts
already aa rahe hain — proof hai ki email alerts ON hain).

1. Google Account → **Security** → **2-Step Verification** ON karo.
2. https://myaccount.google.com/apppasswords → naam `youpi bot` → **Create**.
3. 16-char password copy karke Render ke `GMAIL_APP_PASSWORD` me daalo (spaces hata do).

Iske baad: customer paisa bhejta hai → Kotak email aata hai → bot amount ka
**exact paise** match karke 1-2 min me solution deliver kar deta hai. Phone off ho
ya aap so raho — koi farq nahi.

---

## Verification order (cloud)

1. **Gmail bank email** — exact paise match + DKIM pass + bank domain only.
2. **YouPI `payment_observations`** — agar wo engine chal raha ho.
3. **Owner tap** — Telegram par ✅ / ❌ card (jab upar dono fail hon).

Ek credit sirf ek hi ticket unlock kar sakta hai (`sms_id` lock).

## Local (phone) par bhi chala sakte hain
`bash start.sh` — SMS path bhi chalta hai (root). Cloud me root nahi hota to SMS
path apne aap off rehta hai, `/stats` me dikhta hai.

## Demo / test
`/stats` — auto-verify ready hai ya nahi, aaj ka revenue
`/sms` — SMS path (phone only)
`/pending` — verify pending tickets
