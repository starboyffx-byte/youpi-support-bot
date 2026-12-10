# Cloud deploy — Cloudflare Worker (phone off ho to bhi bot chalta hai)

Bot **webhook** mode me chalta hai: Telegram khud Worker ko message bhejta hai,
isliye na long-polling chahiye, na koi server jo 24x7 jaga rahe. Free plan par
hamesha on rehta hai, phone band ho to bhi.

- **Live URL:** `https://youpi-support-bot.youpi-support.workers.dev`
- **Webhook:** `/tg` (secret token header se protected)
- **Health:** `/health`
- **Storage:** Cloudflare KV namespace `youpi-bot`

`render.yaml`, `Dockerfile` aur GitHub keep-alive workflow ab **use nahi hote**
(sirf local Python bot ke liye reference hain).

---

## Files

| File | Kaam |
|---|---|
| `worker/worker.js` | Worker source — yahan edit karein |
| `worker/build.mjs` | `kb.json` ko worker ke andar inline karke `dist.js` banata hai |
| `worker/dist.js` | Built bundle — **yahi upload hota hai** |
| `kb.json` | Saari Hinglish copy (6 categories). Sirf `<b>` tags, raw `&` nahi |

## Build

```bash
node worker/build.mjs        # worker/dist.js banata hai
```

## Deploy

Cloudflare API se seedha upload (wrangler ki zaroorat nahi — is device par
workerd arm64 par nahi chalta):

```bash
T=/data/user/0/ai.antigem/files/usr/tmp/opencode
set -a; . ~/.config/youpi/cf.env; set +a
ACCT=25c806c8dc6580374b5eeb328be678c4

curl -X PUT "https://api.cloudflare.com/client/v4/accounts/$ACCT/workers/scripts/youpi-support-bot" \
  -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" \
  -F "metadata=@$T/meta.json;type=application/json" \
  -F "worker.js=@worker/dist.js;type=application/javascript+module;filename=worker.js"
```

`filename=worker.js` **zaroori** hai, warna `10021 No such module: worker.js` aata hai.

`$T/meta.json` me saare bindings hain (KV + vars). Neeche reference:

| Binding | Value |
|---|---|
| `BOT` (KV namespace) | `c6890341b7eb4ca6a2301216e644d10c` |
| `BOT_TOKEN` | BotFather token |
| `OWNER_TG_ID` | `1338279885` |
| `WEBHOOK_SECRET` | random, `setWebhook` ke `secret_token` se match |
| `UPI_ID` | `8789221890@kotakbank` |
| `UPI_NAME` | `Vicky Kumar Das` |
| `PRICE_BASIC` / `PRICE_PRIORITY` | `2000` / `5000` |
| `BRAND` | `YouPI · SkillCraft Pay Support` |
| `CLAIM_CODE` | pehle user ko owner banane ka one-time code |

## Webhook set karna (ek baar)

```bash
TOKEN=<bot token>
S=$(cat /data/user/0/ai.antigem/files/usr/tmp/opencode/whsec.txt)
curl "https://api.telegram.org/bot$TOKEN/setWebhook" \
  -d "url=https://youpi-support-bot.youpi-support.workers.dev/tg" \
  -d "secret_token=$S" \
  -d 'allowed_updates=["message","callback_query"]'
```

## Test

```bash
curl https://youpi-support-bot.youpi-support.workers.dev/health
# {"ok":true,"bot":"youpi-support",...}
```

Galat secret ke saath POST → `403`. Sahi secret → `200`.

Poora flow (Node, fake KV + fake Telegram) yahan test hota hai:
`/data/user/0/ai.antigem/files/usr/tmp/opencode/test_worker.mjs`

## Payment verify kaise hota hai

1. Customer plan chunta hai → ticket + QR (exact paise, jaise ₹2,000.96) milta hai.
2. Last paise (96) hi verification code hai — usse unique payment match hota hai.
3. Customer UTR/screenshot bhejta hai → **owner ke paas Approve/Reject card** aata hai.
4. Approve tap → solution turant customer ko chala jata hai.

Gmail se auto-verify (`findGmailCredit()`) phase 2 hai — abhi `null` return karta
hai, yaani owner ka tap hi confirm karta hai. Gmail app password milne par
IMAP se credit email match ho jayegi aur approve auto ho jayega.

## Owner commands

`/stats` `/pending` `/approve <id>` `/reject <id>` `/say <id> <text>`
`/broadcast <text>` `/pause` `/resume` `/help`

## Note

Is device ke network par kabhi-kabhi `*.workers.dev` TLS par block hota hai —
us waqt sirf bahar se (webfetch) Worker reach hota hai. Telegram ko farak nahi
padta, wo apne side se deliver karta rehta hai.
