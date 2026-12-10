/**
 * YouPI Support Bot — Cloudflare Worker (Telegram webhook, KV storage)
 * Always on, no phone needed. Payment auto-check hook points at the bottom.
 */

const KB = {"brand":"YouPI · SkillCraft Pay","support_hours":"24x7 auto-diagnosis, owner reply 9 AM - 11 PM","categories":{"payment_not_shown":{"label":"💳 Payment success hua, par panel/order me nahi dikha","keywords":["payment nahi","paisa kat","success","nahi dikh","pending","processing","order","debit","cut gaya","failed"],"triage":["Payment kis app se kiya — GPay, PhonePe, Paytm ya direct bank app?","Exact amount aur time bataiye (jaise ₹1,499, 9:42 PM)?","Payment app me status kya dikha raha hai — Success, Processing ya Failed?"],"free_checks":["Payment app → History me us transaction ka <b>UTR / reference number</b> copy kar lein (12 digit).","Bank SMS / statement me debit entry check karein — amount exactly match ho raha hai ya nahi.","Merchant panel → Payments → filter <b>ALL + SUCCESS + PROCESSING</b>, aur order ID se search karein (status filter sirf 'SUCCESS' par chhoda ho to pending order dikhta hi nahi)."],"likely":["<b>Sabse common (60-70%):</b> UPI app ne paisa debit kar liya, par beneficiary bank ne credit reject/pending rakha — NPCI auto-reverse 24-48 ghante me karta hai. Ye merchant ki galti nahi hoti.","<b>Dusra (20%):</b> Order ID mismatch — purane link/QR se payment hua, isliye naye session se match nahi hua aur panel 'INITIATED' par atka hai.","<b>Teesra (10-15%):</b> Bank ka credit SMS observer tak nahi pahuncha (DND, dual-SIM, battery optimisation). Paisa aa gaya par system ko pata nahi chala — manual reconcile chahiye."],"plan_basic":"payment_not_shown_basic","plan_priority":"payment_not_shown_priority","plan_basic_text":"<b>Step 1 — Proof nikaalein:</b> UPI app → History → transaction → 'Details' → UTR copy karein. Screenshot me amount, time aur UTR dikhna chahiye.\n<b>Step 2 — Bank se confirm karein:</b> Kotak/bank app → Statement → us amount ki credit entry ka reference number note karein. Dono UTR same hone chahiye.\n<b>Step 3 — Panel reconcile:</b> Admin panel → Payments → search UTR. Agar record nahi hai to 'Manual Entry / Reconcile' se UTR + amount daal kar status SUCCESS karein.\n<b>Step 4 — Auto-attribution fix:</b> Payment settings → Receiving account → UPI ID aur payee naam exactly bank passbook jaisa hone chahiye. Observer device par DND off, battery optimisation off, aur SMS permission ON rakhein.\n<b>Step 5 — Customer ko reply:</b> Ek short message template bhej diya jayega jo aap copy-paste kar sakein.","plan_priority_text":"Basic steps ke saath main aapke actual data par ye karunga:\n<b>1.</b> Aapke UTR / order ID se DB me session aur observation match karunga.\n<b>2.</b> Observer pipeline check — SMS/Gmail observer live hai ya nahi, last alert kab aaya.\n<b>3.</b> Queue/slot stuck session clear karunga (jo naye payments block kar raha hota hai).\n<b>4.</b> Webhook replay + signature verify karke merchant ko SUCCESS event dobara bhejunga.\n<b>5.</b> 7 din tak follow-up — har naye failed case par same-day reply.\n<b>6.</b> Aapke storefront ke liye ready reconciliation script/SOP bhi de dunga."},"settlement":{"label":"💸 Settlement / withdrawal nahi aaya","keywords":["settlement","payout","withdraw","paise nahi aaye","account me nahi","transfer","T+2","hold","balance"],"triage":["Kaunsa account hai — Kotak, HDFC, SBI ya dusra?","Kitna amount aur kis date ka settlement pending hai?","Bank statement me credit dikha hai ya bilkul nahi?"],"free_checks":["Bank app → Statement → last 7 din ki <b>credit</b> entries filter karein (sirf debit dekhne se credit miss ho jata hai).","Settlement cycle yaad rakhein: UPI P2P seedha account me aata hai, par aggregator/merchant settlement T+1 se T+3 hota hai.","Agar amount ₹1 lakh se zyada hai to bank ka daily/nightly limit check karein — hold lag jata hai.","Merchant panel → Settlements → status 'ON_HOLD' / 'UNDER_REVIEW' hai kya, aur reason note karein."],"likely":["<b>Sabse common:</b> Weekend/holiday ki wajah se settlement next working day par shift ho gaya (Fri-Sun transactions Monday ko).","<b>Risk hold:</b> sudden high volume ya naye account par bank ka automated review — paisa safe hota hai, sirf release late hota hai.","<b>Wrong account:</b> settlement account me IFSC/account number update hua ho par verification pending ho."],"plan_basic_text":"<b>Step 1 — Timeline nikalein:</b> Settlement report export karein (date, gross, fees, net, UTR).\n<b>Step 2 — Bank match:</b> Net amount se statement me credit search karein. Mila to settlement complete hai, panel ka status hi galat hai.\n<b>Step 3 — Hold clear:</b> Panel → Settlement settings → account verification complete karein (penny drop / cancelled cheque).\n<b>Step 4 — Limit fix:</b> Bank branch/NetBanking se daily UPI limit badhwayein ya settlement ko 2 din me split karein.\n<b>Step 5 — Escalation:</b> Agar 3 working day se zyada ho gaya to bank ko likhit complaint + reference number — template diya jayega.","plan_priority_text":"<b>1.</b> Main aapke actual settlement report aur bank statement ko line-by-line match karunga.\n<b>2.</b> Missing UTR ka root cause (observer, webhook, limit, hold) pakadunga.\n<b>3.</b> Bank complaint / escalation draft ready kar dunga, reference ke saath.\n<b>4.</b> Settlement split plan banaunga taaki high volume par hold na lage.\n<b>5.</b> 7 din follow-up + har din status update."},"api_integration":{"label":"🔌 API / Webhook / Integration error","keywords":["api","webhook","integration","error","500","401","403","signature","callback","code","sdk","key","invalid","cors","cors","json"],"triage":["Kaunsi API call fail ho rahi hai — create payment, status check ya webhook?","Exact error mila hai? (status code + error message paste kar dein)","Aap Node.js, PHP, Laravel, Python ya kisi aur stack par ho?"],"free_checks":["Webhook <b>signature</b> verify ho raha hai? Raw body (parsed JSON nahi) se HMAC-SHA256 nikaalna hota hai — 90% 401 isi wajah se aate hain.","Amount <b>paise</b> me ja raha hai? ₹499 = 49900. Rupees bhejne par 'amount invalid' aata hai.","Webhook URL <b>public HTTPS</b> hai? localhost / http / self-signed par Telegram/bank callback nahi pahunchta.","Idempotency key bhej rahe hain? Warna duplicate payment sessions ban jate hain."],"likely":["<b>401/403:</b> API key header galat (`Authorization: Bearer` vs `X-API-Key`) ya key rotate ho gayi.","<b>Webhook nahi aa raha:</b> firewall/ngrok band ho gaya, ya endpoint 200 ke bajaye 500 return kar raha hai — gateway retry ke baad drop kar deta hai.","<b>Signature mismatch:</b> secret me trailing space / newline, ya JSON.stringify ke badle raw body use nahi hua.","<b>CORS:</b> frontend se direct call kar rahe hain — gateway call server se honi chahiye, browser se nahi."],"plan_basic_text":"<b>Step 1 — Key check:</b> panel → Developers → API keys → key active hai, environment (test/live) match karta hai.\n<b>Step 2 — cURL test:</b> Postman/cURL se pehle direct call karein. Wahi fail ho to key/URL ka issue hai, code ka nahi.\n<b>Step 3 — Signature:</b> raw request body + secret se HMAC-SHA256 nikaal kar `X-Signature` se compare karein (timing-safe).\n<b>Step 4 — Webhook:</b> endpoint ko 200 return karwayein 5 second ke andar, processing background queue me daalein.\n<b>Step 5 — Retry:</b> idempotency key + webhook replay button se missed events dobara bhejein.\n<b>Step 6:</b> Kaam karta sample code (Node + PHP) bhej diya jayega.","plan_priority_text":"<b>1.</b> Main aapka code/response pair dekh kar exact line pakadunga (screenshot ya code paste kar dein).\n<b>2.</b> Live server par webhook test bhej kar log verify karunga.\n<b>3.</b> Signature verification ka working snippet aapke stack me likh dunga.\n<b>4.</b> Retry + idempotency + error handling add kar dunga taaki duplicate na bane.\n<b>5.</b> Deployment (domain/SSL/firewall) tak guided setup.\n<b>6.</b> 7 din support, har break par same-day fix."},"account_blocked":{"label":"🔒 Account block / KYC / limit issue","keywords":["block","ban","kyc","freeze","limit","hold","verify","suspend","account band","restrict","document"],"triage":["Kya message aaya hai — account panel me ya bank SMS me? (exact words)","KYC complete hai? PAN + bank statement upload hua tha?","Block kab se hai aur us time kitna volume/amount aa raha tha?"],"free_checks":["Panel → Compliance/KYC → pending document ka naam note karein (PAN, GST, bank proof, selfie).","Bank SMS/email me 'review', 'freeze', 'limit exceeded' keyword search karein — reason wahin likha hota hai.","Agar sudden high volume tha to 24 ghante transactions rok dein — review jaldi clear hota hai.","Duplicate account / same PAN se dusra account hai kya? Bank use risk mark karta hai."],"likely":["<b>KYC pending:</b> ek document adhura — sabse aasan fix, 24h me clear ho jata hai.","<b>Velocity flag:</b> 24h me limit se zyada credit — bank ka automated hold, 2-7 din.","<b>Chargeback/fraud report:</b> kisi customer ne dispute kiya — proof chahiye (invoice, chat, delivery proof).","<b>Ye permanent ban nahi hota</b> — 95% case temporary review hota hai, par bina document ke clear nahi hota."],"plan_basic_text":"<b>Step 1 — Reason nikalein:</b> SMS/email/panel se exact hold reason copy karein.\n<b>Step 2 — Documents ready:</b> PAN, Aadhaar (masked), bank statement 3 mahine, business proof (GST/udyam/invoice), aur ek short 'what I sell' note.\n<b>Step 3 — Reply draft:</b> bank/aggregator ko structured reply — hold reason, proof attach, expected resolution date.\n<b>Step 4 — Alternate rail:</b> jab tak review chal raha hai, dusre receiving account se collection chalu rakhein (merchant ke naam par hi).\n<b>Step 5 — Repeat na ho:</b> per-day volume cap aur KYC update reminders set karein.","plan_priority_text":"<b>1.</b> Main aapke case ka exact hold reason database/records se cross-check karunga.\n<b>2.</b> Bank/aggregator ke liye complete escalation email draft + attachment list banaunga.\n<b>3.</b> Follow-up timeline aur har reply ka jawab ready karunga.\n<b>4.</b> Backup receiving account setup guided karunga (zero downtime collection).\n<b>5.</b> 7 din daily follow-up jab tak release na ho."},"refund":{"label":"↩️ Refund / double debit / cancel","keywords":["refund","wapas","double","do baar","duplicate","cancel","dispute","chargeback","reverse"],"triage":["Double debit hua hai ya payment ke baad cancel karna hai?","Amount aur date bataiye, UTR bhi ho to bhej dein.","Customer ne bank me complaint ki hai kya?"],"free_checks":["Failed/pending UPI auto-reverse hota hai 24-48h me — usse pehle manual refund na karein, warna double ho jayega.","UPI refund sirf <b>collect request</b> ya bank ke through hota hai, direct 'send money' se nahi (woh naya payment ban jata hai).","Duplicate debit ke case me dono UTR alag hote hain — dono ka screenshot rakhein.","Merchant panel → Payments → Refund button sirf successful payment par kaam karta hai."],"likely":["<b>Double debit:</b> customer ne QR scan karke 2 baar pay kiya — dono success hue. Ek refund karna hoga.","<b>Auto-reverse pending:</b> paisa customer ke account me hi nahi aaya — bank 48h me khud wapas karega.","<b>Chargeback:</b> customer ne bank me dispute kiya — evidence ke bina aap harenge."],"plan_basic_text":"<b>Step 1 — Confirm karein:</b> dono transaction ke UTR compare karein, amount aur time note karein.\n<b>Step 2 — Auto-reverse wait:</b> 48h tak bank se status lein — 'reversed' hai to kuch nahi karna.\n<b>Step 3 — Manual refund:</b> UPI app se exact UTR/ VPA par refund bhejein, screenshot 'refund proof' ke roop me rakhein.\n<b>Step 4 — Panel update:</b> payment status REFUNDED karein, note me UTR daalein — audit ke liye.\n<b>Step 5 — Dispute proof:</b> invoice, delivery proof, chat, aur refund proof ka folder bana kar rakhein.","plan_priority_text":"<b>1.</b> Main dono entries ka match karke confirm karunga — real double debit hai ya auto-reverse pending.\n<b>2.</b> Refund ka exact amount aur rasta (VPA/collect) bataunga.\n<b>3.</b> Customer ke liye professional refund message template.\n<b>4.</b> Dispute/chargeback reply draft with evidence list.\n<b>5.</b> 7 din follow-up jab tak paisa settle na ho."},"other":{"label":"🛠️ Kuch aur problem","keywords":[],"triage":["Problem ek line me likhein — kya ho raha hai aur kab se?","Kaunsi app/panel me problem hai?","Kya error message ya screenshot hai?"],"free_checks":["Problem ko 3 hisson me tod kar likhein: kya kiya → kya expect kiya → actually kya hua.","Jo error message hai uske exact words rakhein — guess mat karein.","Last working time se pehle kya badla (password, key, server, settings)?"],"likely":["Zyadatar 'random' problems ek recent change (key rotate, config edit, deploy) se judi hoti hain.","Agar sab kuch sahi lag raha hai aur sirf ek device par problem hai — cache/permissions ka issue hota hai.","Duplicate/dusra account ya purana app version bhi common reason hai."],"plan_basic_text":"<b>Step 1:</b> Problem statement + exact error + last working timestamp likhein.\n<b>Step 2:</b> Recent changes list karein aur ek-ek revert karke test karein.\n<b>Step 3:</b> Cache/update/permissions check karein.\n<b>Step 4:</b> Ek clean test case banayein (naya customer, chhota amount).\n<b>Step 5:</b> Aapke case ke hisaab se exact fix steps bhej diye jayenge.","plan_priority_text":"<b>1.</b> Main aapke case ko detail me sun kar root cause pakadunga.\n<b>2.</b> Live setup/panel me guided fix karunga.\n<b>3.</b> Prevent checklist banaunga.\n<b>4.</b> 7 din follow-up."}}};

const IST_OFFSET = 5.5 * 60 * 60 * 1000;

/* ------------------------------------------------------------------ utils */
function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}
function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
function money(paise) {
  const n = Number(paise || 0) / 100;
  return "₹" + n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function nowIso() {
  return new Date().toISOString();
}
function istStr(iso) {
  const d = new Date(iso || Date.now());
  const t = new Date(d.getTime() + IST_OFFSET);
  return t.toISOString().slice(0, 16).replace("T", " ") + " IST";
}
function rand(n) {
  return Math.floor(Math.random() * n);
}
function pick(arr) {
  return arr[rand(arr.length)];
}

/* -------------------------------------------------------------- telegram */
async function tg(env, method, payload) {
  const r = await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload || {}),
  });
  let data = null;
  try {
    data = await r.json();
  } catch (e) {
    data = { ok: false, description: "bad json " + r.status };
  }
  if (!data.ok) console.log("tg error", method, JSON.stringify(data).slice(0, 300));
  return data;
}
async function send(env, chatId, text, kb) {
  const body = { chat_id: chatId, text, parse_mode: "HTML", disable_web_page_preview: true };
  if (kb) body.reply_markup = { inline_keyboard: kb };
  return tg(env, "sendMessage", body);
}
async function edit(env, chatId, messageId, text, kb) {
  const body = { chat_id: chatId, message_id: messageId, text, parse_mode: "HTML", disable_web_page_preview: true };
  if (kb) body.reply_markup = { inline_keyboard: kb };
  return tg(env, "editMessageText", body);
}
async function sendPhoto(env, chatId, photo, caption, kb) {
  const body = { chat_id: chatId, photo, caption, parse_mode: "HTML" };
  if (kb) body.reply_markup = { inline_keyboard: kb };
  return tg(env, "sendPhoto", body);
}
async function answerCb(env, id, text) {
  return tg(env, "answerCallbackQuery", { callback_query_id: id, text: text || "" });
}

/* ------------------------------------------------------------------- KV */
const K = {
  user: (id) => `u:${id}`,
  ticket: (id) => `t:${id}`,
  cfg: "cfg",
  claim: (k) => `claim:${k}`,
  users: "idx:users",
  verify: "idx:verify",
};

async function getJSON(env, key, dflt) {
  const v = await env.BOT.get(key);
  if (!v) return dflt === undefined ? null : dflt;
  try {
    return JSON.parse(v);
  } catch (e) {
    return dflt === undefined ? null : dflt;
  }
}
async function putJSON(env, key, obj, opts) {
  return env.BOT.put(key, JSON.stringify(obj), opts);
}

async function cfg(env) {
  return getJSON(env, K.cfg, { seq: 100, owner: 0, paused: "0", paused_at: 0, bot_username: "" });
}
async function saveCfg(env, c) {
  return putJSON(env, K.cfg, c);
}
async function ownerId(env) {
  const c = await cfg(env);
  return Number(env.OWNER_TG_ID || c.owner || 0);
}
async function isOwner(env, id) {
  const o = await ownerId(env);
  return !!o && Number(id) === o;
}

async function getUser(env, id) {
  return getJSON(env, K.user(id), null);
}
async function upsertUser(env, from) {
  const id = from.id;
  let u = await getUser(env, id);
  const name = [from.first_name, from.last_name].filter(Boolean).join(" ");
  if (!u) {
    u = { id, username: from.username || "", name, state: "new", category: "", data: {}, banned: 0, first: nowIso(), last: nowIso() };
    const list = await getJSON(env, K.users, []);
    if (list.indexOf(id) < 0) {
      list.push(id);
      await putJSON(env, K.users, list.slice(-3000));
    }
  } else {
    u.username = from.username || u.username || "";
    u.name = name || u.name || "";
    u.last = nowIso();
  }
  await putJSON(env, K.user(id), u);
  return u;
}
async function setUser(env, id, patch) {
  const u = (await getUser(env, id)) || { id, state: "new", data: {} };
  const next = Object.assign({}, u, patch, { last: nowIso() });
  await putJSON(env, K.user(id), next);
  return next;
}

/* --------------------------------------------------------------- tickets */
async function nextTicketId(env) {
  const c = await cfg(env);
  let id = Number(c.seq || 100) + 1;
  // KV has no atomic increment: bump past any id that already exists.
  while (await getTicket(env, id)) id++;
  c.seq = id;
  await saveCfg(env, c);
  return id;
}
async function getTicket(env, id) {
  return getJSON(env, K.ticket(id), null);
}
async function saveTicket(env, t) {
  t.updated_at = nowIso();
  await putJSON(env, K.ticket(t.id), t);
  return t;
}
async function openAmounts(env) {
  const list = await getJSON(env, K.verify, []);
  const out = [];
  for (const id of list.slice(-40)) {
    const t = await getTicket(env, id);
    if (t && (t.status === "awaiting_payment" || t.status === "awaiting_verify")) out.push(Number(t.amount_paise));
  }
  return out;
}
async function pendingTicket(env, id) {
  const list = await getJSON(env, K.verify, []);
  if (list.indexOf(id) < 0) {
    list.push(id);
    await putJSON(env, K.verify, list.slice(-200));
  }
}
async function closePending(env, id) {
  const list = await getJSON(env, K.verify, []);
  await putJSON(env, K.verify, list.filter((x) => x !== id));
}
async function pickAmount(env, baseRupees) {
  const used = await openAmounts(env);
  const base = baseRupees * 100;
  for (let i = 0; i < 200; i++) {
    const code = 1 + rand(99);
    const amt = base + code;
    if (used.indexOf(amt) < 0) return amt;
  }
  return base + 1 + rand(99);
}
function upiUri(env, t) {
  const amt = (Number(t.amount_paise) / 100).toFixed(2);
  const tn = `YOUPI${t.id}`;
  const pn = encodeURIComponent(env.UPI_NAME || "YouPI");
  return `upi://pay?pa=${env.UPI_ID}&pn=${pn}&am=${amt}&cu=INR&tn=${tn}`;
}
function qrUrl(env, t) {
  return `https://api.qrserver.com/v1/create-qr-code/?size=520x520&margin=8&data=${encodeURIComponent(upiUri(env, t))}`;
}

/* ---------------------------------------------------------------- reopen */
async function notifyOwner(env, text, kb) {
  const o = await ownerId(env);
  if (o) await send(env, o, text, kb);
}
async function notifyPending(env, t, reason) {
  const o = await ownerId(env);
  if (!o) return;
  await send(
    env,
    o,
    `⏳ <b>Payment verify karna hai</b> — Ticket #${t.id}\n` +
      `User: ${esc(t.name || "")} @${esc(t.username || "-")} · <code>${t.tg_id}</code>\n` +
      `Plan: ${t.plan} · ${money(t.amount_paise)}\n` +
      `UTR: <code>${esc(t.utr || "-")}</code>\n${esc(reason)}`,
    [
      [
        { text: "✅ Approve", callback_data: `own_ok:${t.id}` },
        { text: "❌ Reject", callback_data: `own_no:${t.id}` },
      ],
    ]
  );
}

/* -------------------------------------------------------------------- ui */
function menuKb() {
  const cats = Object.keys(KB.categories);
  const rows = [];
  for (let i = 0; i < cats.length; i += 2) {
    const row = [{ text: KB.categories[cats[i]].label.slice(0, 38), callback_data: `cat:${cats[i]}` }];
    if (cats[i + 1]) row.push({ text: KB.categories[cats[i + 1]].label.slice(0, 38), callback_data: `cat:${cats[i + 1]}` });
    rows.push(row);
  }
  return rows;
}
function plansKb(env) {
  return [
    [{ text: `✅ Basic — ₹${Number(env.PRICE_BASIC || 2000).toLocaleString("en-IN")}`, callback_data: "plan:basic" }],
    [{ text: `⚡ Priority — ₹${Number(env.PRICE_PRIORITY || 5000).toLocaleString("en-IN")}`, callback_data: "plan:priority" }],
    [{ text: "◀️ Problem badlein", callback_data: "menu" }],
  ];
}
function payKb(tid, t, env) {
  const rows = [
    [{ text: "✅ Payment ho gaya", callback_data: `paid:${tid}` }],
  ];
  if (env && env.UPI_ID) {
    rows.push([
      { text: "📋 UPI ID copy", copy_text: { text: String(env.UPI_ID) } },
      { text: "📋 Exact amount copy", copy_text: { text: (Number(t.amount_paise) / 100).toFixed(2) } },
    ]);
    rows.push([{ text: "📲 UPI payment link copy", copy_text: { text: upiUri(env, t) } }]);
  }
  rows.push([{ text: "🔙 Plan badlein", callback_data: `replan:${tid}` }]);
  rows.push([{ text: "❌ Cancel", callback_data: `cancel:${tid}` }]);
  return rows;
}
function triKb() {
  return [[{ text: "⏭ Skip", callback_data: "tri:skip" }, { text: "❌ Cancel", callback_data: "menu" }]];
}

function welcome(env) {
  return (
    `👋 <b>${esc(env.BRAND || "YouPI Support")}</b>\n\n` +
    "Main aapki payment / settlement / integration problem <b>free me diagnose</b> karta hoon.\n" +
    "Poora step-by-step solution aur follow-up paid hota hai — pehle main aapko batata hoon ki problem kya hai.\n\n" +
    "Apni problem choose karein (ya seedha likh dein) 👇"
  );
}

/* ---------------------------------------------------------------- triage */
function classify(text) {
  const t = String(text || "").toLowerCase();
  const scores = {};
  for (const key of Object.keys(KB.categories)) {
    let s = 0;
    for (const kw of KB.categories[key].keywords || []) {
      if (kw && t.indexOf(kw) >= 0) s += kw.length > 5 ? 2 : 1;
    }
    scores[key] = s;
  }
  let best = "other";
  let bestScore = 0;
  for (const k of Object.keys(scores)) if (scores[k] > bestScore) { best = k; bestScore = scores[k]; }
  return bestScore > 0 ? best : "other";
}
function extractId(text) {
  const m12 = String(text || "").match(/\b(\d{12})\b/);
  if (m12) return m12[1];
  const mu = String(text || "").match(/\b([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b/i);
  return mu ? mu[1] : null;
}

async function startFlow(env, chatId, u) {
  await setUser(env, chatId, { state: "menu", data: {} });
  await send(env, chatId, welcome(env), menuKb());
}

async function beginTriage(env, chatId, category) {
  const cat = KB.categories[category] || KB.categories.other;
  await setUser(env, chatId, {
    state: "triage",
    category,
    data: { category, answers: [], i: 0, ids: [] },
  });
  await send(
    env,
    chatId,
    `${cat.label}\n\n<b>3 chhote sawaal</b> — sirf 1 minute.\n\n<b>1/${cat.triage.length}</b> ${cat.triage[0]}`,
    triKb()
  );
}

async function triageNext(env, chatId, u, answer) {
  const d = Object.assign({ category: "other", answers: [], i: 0, ids: [] }, u.data || {});
  const cat = KB.categories[d.category] || KB.categories.other;
  if (answer) {
    d.answers = (d.answers || []).concat([String(answer).slice(0, 500)]);
    const found = extractId(answer);
    if (found) d.ids = (d.ids || []).concat([found]);
  }
  let i = (d.i || 0) + 1;
  if (i >= cat.triage.length) {
    d.i = i;
    await setUser(env, chatId, { data: d });
    u.data = d;
    await showDiagnosis(env, chatId, u, cat, d);
    return;
  }
  d.i = i;
  await setUser(env, chatId, { data: d });
  await send(env, chatId, `<b>${i + 1}/${cat.triage.length}</b> ${cat.triage[i]}`, triKb());
}

async function showDiagnosis(env, chatId, u, cat, d) {
  const answers = d.answers || [];
  const qsum = answers.length ? answers.slice(0, 3).map(esc).join(" · ") : esc(d.category || "");
  const parts = [
    `🔍 <b>Free diagnosis</b>\n<i>Aapke jawab:</i> ${qsum}`,
    "\n<b>Abhi ye check karein (free):</b>\n" + cat.free_checks.map((c, i) => `${i + 1}. ${c}`).join("\n"),
    "\n<b>Sabse zyada chance isi ka hai:</b>\n" + cat.likely.map((c) => `• ${c}`).join("\n"),
    "\n━━━━━━━━━━━━━━━\n" +
      "<b>Poora solution</b> — exact steps, settings, code/screenshot + follow-up:\n" +
      `• ✅ <b>Basic — ₹${Number(env.PRICE_BASIC || 2000).toLocaleString("en-IN")}</b> · complete step-by-step, aap khud apply karein, 48h support\n` +
      `• ⚡ <b>Priority — ₹${Number(env.PRICE_PRIORITY || 5000).toLocaleString("en-IN")}</b> · same-day, main guided setup karunga + 7 din follow-up\n\n` +
      "Payment seedha UPI (Kotak) me aati hai. Plan choose karein 👇",
  ];
  for (let i = 0; i < parts.length; i++) {
    await send(env, chatId, parts[i], i === parts.length - 1 ? plansKb(env) : null);
  }
  await setUser(env, chatId, { state: "diag", data: d });
}

async function createTicket(env, chatId, u, plan) {
  const d = u.data || {};
  const category = u.category || d.category || "other";
  const base = plan === "priority" ? Number(env.PRICE_PRIORITY || 5000) : Number(env.PRICE_BASIC || 2000);
  const amount = await pickAmount(env, base);
  const id = await nextTicketId(env);
  const t = {
    id,
    tg_id: chatId,
    username: u.username || "",
    name: u.name || "",
    category,
    plan,
    amount_paise: amount,
    utr: "",
    note: `YOUPI${id}`,
    status: "awaiting_payment",
    created_at: nowIso(),
    updated_at: nowIso(),
    paid_at: "",
    delivered_at: "",
    via: "",
  };
  await saveTicket(env, t);
  await pendingTicket(env, id);
  return t;
}

async function sendPaymentRequest(env, chatId, u, plan) {
  // ek user ke paas ek hi open payment ticket rahe
  const prevId = (u.data || {}).tid;
  if (prevId) {
    const prev = await getTicket(env, prevId);
    if (prev && prev.status === "awaiting_payment") {
      prev.status = "cancelled";
      await saveTicket(env, prev);
      await closePending(env, prev.id);
    }
  }
  const t = await createTicket(env, chatId, u, plan);
  await setUser(env, chatId, { state: "await_pay", data: Object.assign({}, u.data || {}, { tid: t.id }) });
  const code = String(t.amount_paise % 100).padStart(2, "0");
  const caption =
    `🧾 <b>Ticket #${t.id} · ${plan.charAt(0).toUpperCase() + plan.slice(1)} plan</b>\n` +
    `💰 Amount: <b>${money(t.amount_paise)}</b>\n` +
    `🔐 Last <b>${code} paise</b> aapka verification code hai — bilkul yahi amount bhejein, tabhi payment auto-match hogi.\n\n` +
    `📲 UPI ID (tap karke copy karein):\n<code>${env.UPI_ID}</code> (${esc(env.UPI_NAME || "")})\n` +
    `📝 Note me likhein: <code>YOUPI${t.id}</code>\n\n` +
    "Payment ke baad neeche <b>✅ Payment ho gaya</b> dabaiye, ya UTR (12 digit) bhej dein.";
  try {
    const r = await sendPhoto(env, chatId, qrUrl(env, t), caption, payKb(t.id, t, env));
    if (!r || !r.ok) await send(env, chatId, caption + `\n\nQR: ${qrUrl(env, t)}`, payKb(t.id, t, env));
  } catch (e) {
    await send(env, chatId, caption, payKb(t.id, t, env));
  }
  await notifyOwner(
    env,
    `🆕 <b>Ticket #${t.id}</b> — ${esc(t.name || "user")} (@${esc(t.username || "-")})\n` +
      `Plan: ${plan} · ${money(t.amount_paise)}\nCategory: ${esc(t.category)}\nPayment request bheji gayi.`
  );
}

async function deliver(env, t, via) {
  const cat = KB.categories[t.category] || KB.categories.other;
  const body = (t.plan === "priority" ? cat.plan_priority_text : cat.plan_basic_text) || cat.plan_basic_text || "";
  const auto = via !== "owner" && via !== "owner-cmd";
  const text =
    `✅ <b>Payment received</b> — Ticket #${t.id}\n` +
    `${auto ? "Auto-verified" : "Verified by owner"} · ${money(t.amount_paise)}\n\n` +
    `<b>Aapka solution (${t.plan} plan)</b>\n${body}\n\n` +
    "━━━━━━━━━━━━━━━\n" +
    "Agar apply karte waqt kahin atkein to yahan likh dein — main owner tak pahuncha dunga aur same ticket par reply milega. Screenshot/error bhejna sabse fast hota hai.";
  await send(env, t.tg_id, text);
  t.status = "delivered";
  t.paid_at = t.paid_at || nowIso();
  t.delivered_at = nowIso();
  t.via = via;
  await saveTicket(env, t);
  await closePending(env, t.id);
  await setUser(env, t.tg_id, { state: "delivered" });
  await notifyOwner(
    env,
    `💰 <b>Ticket #${t.id} delivered</b> (${via}) — ${money(t.amount_paise)}\n` +
      `${esc(t.name || "")} @${esc(t.username || "-")} · ${t.category}/${t.plan}`
  );
}

async function handleProof(env, chatId, u, text, photoFileId) {
  const tid = (u.data || {}).tid;
  let t = tid ? await getTicket(env, tid) : null;
  if (!t) {
    await send(env, chatId, "Ticket nahi mila. /start se dobara shuru karein.");
    return;
  }
  if (t.status === "delivered") {
    await send(env, chatId, "Ye ticket already delivered hai ✅");
    return;
  }
  if (t.status === "cancelled" || t.status === "rejected") {
    await send(env, chatId, "Ye ticket band ho chuka hai. /start se naya ticket banayein.");
    return;
  }
  const m = String(text || "").match(/\b(\d{10,16})\b/);
  if (m) {
    t.utr = m[1];
    await saveTicket(env, t);
  }
  if (photoFileId) {
    t.proof_file_id = photoFileId;
    await saveTicket(env, t);
  }
  const hit = await findPayment(env, t);
  if (hit) {
    const claimed = await getJSON(env, K.claim(hit.id), null);
    if (claimed && claimed !== t.id) {
      // already used by another ticket -> fall through to manual verify
    } else {
      await putJSON(env, K.claim(hit.id), t.id);
      t.via = hit.via;
      await saveTicket(env, t);
      await send(env, chatId, "✅ Payment auto-verify ho gayi, ek second…");
      await deliver(env, t, hit.via);
      return;
    }
  }
  const firstReport = t.status !== "awaiting_verify";
  t.status = "awaiting_verify";
  await saveTicket(env, t);
  await pendingTicket(env, t.id);
  await setUser(env, chatId, { state: "await_verify", data: Object.assign({}, u.data || {}, { tid: t.id }) });
  await send(
    env,
    chatId,
    "🙏 Note kar liya. Verification chalu hai (usually 1-10 min).\n\n" +
      "Bank ka credit alert match hote hi solution turant aa jayega. Warna owner ko alert chala gaya hai — approve hote hi solution bhej diya jayega.\n\n" +
      "Tab tak aap /status se dekh sakte hain."
  );
  if (firstReport) await notifyPending(env, t, "Customer ne payment done bola.");
}

async function statusCmd(env, chatId) {
  const list = await getJSON(env, K.verify, []);
  let t = null;
  for (const id of list.slice().reverse()) {
    const c = await getTicket(env, id);
    if (c && Number(c.tg_id) === Number(chatId)) { t = c; break; }
  }
  if (!t) {
    const u = await getUser(env, chatId);
    if (u && u.data && u.data.tid) t = await getTicket(env, u.data.tid);
  }
  if (!t) {
    await send(env, chatId, "Abhi koi active ticket nahi hai. /start se problem batayein.");
    return;
  }
  await send(
    env,
    chatId,
    `🎫 <b>Ticket #${t.id}</b>\nStatus: <b>${t.status}</b>\nPlan: ${t.plan} · ${money(t.amount_paise)}\nBanaya: ${istStr(t.created_at)}`
  );
}

async function humanHandoff(env, chatId, u, text) {
  const id = await nextTicketId(env);
  const t = {
    id, tg_id: chatId, username: u.username || "", name: u.name || "",
    category: u.category || "other", plan: "human", amount_paise: 0,
    note: "human", status: "human", created_at: nowIso(), updated_at: nowIso(),
  };
  await saveTicket(env, t);
  await send(env, chatId, "✅ Owner ko bhej diya hai. Wo khud reply karenge — thoda wait karein.");
  await notifyOwner(env, `🙋 <b>Human support request</b> @${esc(u.username || "-")} <code>${chatId}</code>\n${esc(text)}`);
  await setUser(env, chatId, { state: "human" });
}

/* --------------------------------------------------------------- handler */
const RATE = new Map();
function rateOk(id) {
  const now = Date.now();
  const q = (RATE.get(id) || []).filter((t) => now - t < 60000);
  q.push(now);
  RATE.set(id, q.slice(-25));
  return q.length <= 20;
}

async function handleUpdate(env, upd) {
  try {
    if (upd.message) return await handleMessage(env, upd.message);
    if (upd.callback_query) return await handleCallback(env, upd.callback_query);
  } catch (e) {
    console.log("handler error", String(e && e.stack || e).slice(0, 500));
  }
}

async function handleMessage(env, msg) {
  const chatId = msg.chat.id;
  const from = msg.from || {};
  const tgId = from.id || chatId;
  if (chatId !== tgId) return; // ignore groups
  const u = await upsertUser(env, from);
  if (u.banned) return;
  if (!rateOk(tgId)) return;
  const text = msg.text || msg.caption || "";
  const c = await cfg(env);

  if (await isOwner(env, tgId)) {
    if (text.startsWith("/")) return await ownerCommand(env, tgId, text);
    return await send(env, tgId, "Owner mode: commands ke liye /help. Customer flow test karna ho to dusre account se /start karein.");
  }

  if (text.startsWith("/start")) {
    const parts = text.split(/\s+/);
    if (parts[1] && env.CLAIM_CODE && parts[1] === env.CLAIM_CODE && !c.owner && !env.OWNER_TG_ID) {
      c.owner = tgId;
      await saveCfg(env, c);
      await send(env, tgId, "✅ Aap owner ban gaye. Commands: /stats /pending /approve /reject /say /broadcast /pause /resume");
      return;
    }
    return await startFlow(env, chatId, u);
  }
  if (text === "/status" || text === "/ticket") return await statusCmd(env, chatId);
  if (text === "/cancel") return await startFlow(env, chatId, u);
  if (text === "/human" || text === "/owner" || text === "/admin") return await humanHandoff(env, chatId, u, text);
  if (text === "/help" || text === "/menu") return await startFlow(env, chatId, u);

  if (c.paused === "1") {
    const lastNote = Number((u.data || {}).paused_note || 0);
    if (Date.now() - lastNote > 6 * 3600 * 1000) {
      const d = Object.assign({}, u.data || {}, { paused_note: Date.now() });
      await setUser(env, chatId, { data: d });
      await send(env, chatId, "Support team abhi offline hai. Aap apna message chhod dein — next working window me reply milega.");
    }
    return;
  }

  if (msg.photo) {
    if (u.state === "await_pay" || u.state === "await_verify") {
      return await handleProof(env, chatId, u, "", msg.photo[msg.photo.length - 1].file_id);
    }
    return await send(env, chatId, "Screenshot mil gaya. Pehle problem batayein — /start");
  }
  if (text.startsWith("/")) {
    return await send(env, chatId, "Command samajh nahi aaya. /start se menu kholein.");
  }
  if (/\b(otp|pin|cvv|card number)\b/i.test(text) && /\d{4,}/.test(text)) {
    return await send(env, chatId, "⚠️ Kripya OTP, PIN, CVV ya card number yahan <b>kabhi</b> na bhejein. Main aapse ye kabhi nahi maangunga.");
  }

  if (u.state === "await_verify") return await handleProof(env, chatId, u, text);

  if (u.state === "await_pay") {
    const looksPaid = /\b\d{10,16}\b/.test(text) || /\b(utr|paid|pay kar diya|payment ho gaya|ho gaya|done)\b/i.test(text);
    if (looksPaid) return await handleProof(env, chatId, u, text);
    const t = (u.data || {}).tid ? await getTicket(env, (u.data || {}).tid) : null;
    if (t) {
      await send(
        env,
        chatId,
        `Ticket #${t.id} abhi payment ka wait kar raha hai — amount <b>${money(t.amount_paise)}</b> (last ${String(t.amount_paise % 100).padStart(2, "0")} paise wala code zaroori hai).\n\n` +
          `UPI: <code>${env.UPI_ID}</code>\nPayment ke baad yahan UTR likh dein ya neeche ✅ dabaiye.`,
        payKb(t.id, t, env)
      );
    }
    return;
  }

  if (u.state === "triage") return await triageNext(env, chatId, u, text);

  if (u.state === "diag") {
    const d = Object.assign({}, u.data || {});
    d.answers = (d.answers || []).concat([String(text).slice(0, 500)]);
    await setUser(env, chatId, { data: d });
    return await send(env, chatId, "Note kar liya. Neeche se plan choose karein — ya problem badalne ke liye /start 👇", plansKb(env));
  }

  const cat = classify(text);
  const d = { category: cat, answers: [String(text).slice(0, 800)], i: 0, ids: [] };
  const found = extractId(text);
  if (found) d.ids.push(found);
  await setUser(env, chatId, { state: "triage", category: cat, data: d });
  await send(env, chatId, `Samajh gaya 👍 <b>${esc(KB.categories[cat].label)}</b> lag raha hai.`);
  await send(env, chatId, `<b>1/${KB.categories[cat].triage.length}</b> ${KB.categories[cat].triage[0]}`, triKb());
}

async function handleCallback(env, cb) {
  const tgId = cb.from.id;
  const data = cb.data || "";
  const chatId = cb.message.chat.id;
  const mid = cb.message.message_id;
  const u = await upsertUser(env, cb.from);
  await answerCb(env, cb.id);

  if (data === "menu") {
    await edit(env, chatId, mid, "Menu:\n\nApni problem choose karein 👇", menuKb());
    await setUser(env, tgId, { state: "menu" });
    return;
  }
  if (data.startsWith("cat:")) return await beginTriage(env, tgId, data.slice(4));
  if (data === "tri:skip") {
    if (u.state === "triage") await triageNext(env, tgId, u, null);
    return;
  }
  if (data.startsWith("plan:")) {
    const plan = data.split(":")[1];
    return await sendPaymentRequest(env, tgId, u, plan);
  }
  if (data.startsWith("replan:")) {
    await edit(env, chatId, mid, "Plan choose karein 👇", plansKb(env));
    return;
  }
  if (data.startsWith("cancel:")) {
    const tid = Number(data.split(":")[1]);
    const t = await getTicket(env, tid);
    if (t && t.status === "awaiting_payment") {
      t.status = "cancelled";
      await saveTicket(env, t);
      await closePending(env, tid);
    }
    await send(env, chatId, "Ticket cancel ho gaya. /start se dobara shuru kar sakte hain.");
    return;
  }
  if (data.startsWith("paid:")) {
    const tid = Number(data.split(":")[1]);
    const t = await getTicket(env, tid);
    if (!t) return;
    if (t.status === "delivered") return await send(env, chatId, "Ye ticket already delivered hai ✅");
    await setUser(env, tgId, { state: "await_verify", data: Object.assign({}, u.data || {}, { tid }) });
    return await send(
      env,
      chatId,
      "Payment ki <b>UTR / reference number</b> (12 digit) bhej dein, ya screenshot bhejein.\n\nAuto-match ho gaya to solution turant aa jayega."
    );
  }
  if (data.startsWith("own_ok:") && (await isOwner(env, tgId))) {
    const tid = Number(data.split(":")[1]);
    const t = await getTicket(env, tid);
    if (!t) return;
    await edit(env, chatId, mid, `✅ Ticket #${tid} approve kiya — solution bhej diya.`);
    return await deliver(env, t, "owner");
  }
  if (data.startsWith("own_no:") && (await isOwner(env, tgId))) {
    const tid = Number(data.split(":")[1]);
    const t = await getTicket(env, tid);
    if (!t) return;
    t.status = "rejected";
    await saveTicket(env, t);
    await closePending(env, tid);
    await send(env, t.tg_id, "❌ Payment verify nahi ho payi. Owner se baat karein ya /start se dobara try karein.");
    await edit(env, chatId, mid, `❌ Ticket #${tid} reject.`);
    return;
  }
}

/* -------------------------------------------------------- owner commands */
const OWNER_HELP =
  "<b>Owner commands</b>\n" +
  "/stats — aaj ka summary\n" +
  "/pending — verify pending payments\n" +
  "/approve &lt;ticket&gt; — payment ok, solution bhejo\n" +
  "/reject &lt;ticket&gt; — reject\n" +
  "/say &lt;ticket&gt; &lt;text&gt; — user ko message\n" +
  "/broadcast &lt;text&gt; — sab users ko\n" +
  "/pause — bot band (naye msgs ignore)\n" +
  "/resume — bot chalu\n" +
  "/kb &lt;category&gt; — category ka text\n" +
  "/gtest &lt;amount&gt; — Gmail IMAP auto-verify test\n" +
  "/id — aapki id\n" +
  "/ping — health";

async function ownerCommand(env, tgId, text) {
  const parts = text.trim().split(/\s+/);
  const cmd = parts[0].replace(/^\//, "").split("@")[0];
  const arg = parts[1] || "";
  const rest = text.trim().split(/\s+/).slice(2).join(" ");

  if (cmd === "id") return await send(env, tgId, `Your id: <code>${tgId}</code>`);
  if (cmd === "ping") return await send(env, tgId, "pong 🏓 (cloud, always on)");

  if (cmd === "stats") {
    const today = new Date().toISOString().slice(0, 10);
    const allUsers = await getJSON(env, K.users, []);
    const oid = await ownerId(env);
    const users = allUsers.filter((x) => Number(x) !== Number(oid));
    let created = 0, paid = 0, revenue = 0, pend = 0;
    const list = await getJSON(env, K.verify, []);
    for (const id of list) {
      const t = await getTicket(env, id);
      if (t && t.status === "awaiting_verify") pend++;
    }
    const c = await cfg(env);
    for (let id = Math.max(101, Number(c.seq) - 60); id <= Number(c.seq); id++) {
      const t = await getTicket(env, id);
      if (!t) continue;
      if (String(t.created_at).slice(0, 10) === today) created++;
      if (t.status === "delivered" && String(t.delivered_at).slice(0, 10) === today) {
        paid++;
        revenue += Number(t.amount_paise || 0);
      }
    }
    return await send(
      env,
      tgId,
      `📊 <b>Aaj</b>\n• Users: ${users.length}\n• Tickets aaj: ${created} · Paid: ${paid}\n• Revenue: <b>${money(revenue)}</b>\n` +
        `• Pending verify: ${pend}\n• Auto-verify (bank email): ${env.GMAIL_APP_PASSWORD ? "READY ✅" : "set GMAIL_APP_PASSWORD"}\n` +
        `• Bot: ${c.paused === "1" ? "PAUSED" : "LIVE"}`
    );
  }

  if (cmd === "pending") {
    const list = await getJSON(env, K.verify, []);
    const rows = [];
    for (const id of list.slice(-20).reverse()) {
      const t = await getTicket(env, id);
      if (t && t.status === "awaiting_verify") rows.push(t);
    }
    if (!rows.length) return await send(env, tgId, "Koi pending payment nahi 👍");
    for (const t of rows) {
      await send(
        env,
        tgId,
        `#${t.id} · ${money(t.amount_paise)} · ${t.plan}\n${esc(t.name || "")} @${esc(t.username || "-")} · UTR <code>${esc(t.utr || "-")}</code>\n${istStr(t.created_at)}`,
        [[{ text: "✅ Approve", callback_data: `own_ok:${t.id}` }, { text: "❌ Reject", callback_data: `own_no:${t.id}` }]]
      );
    }
    return;
  }

  if (cmd === "approve") {
    const t = /^\d+$/.test(arg) ? await getTicket(env, Number(arg)) : null;
    if (!t) return await send(env, tgId, "Usage: /approve 112");
    await deliver(env, t, "owner-cmd");
    return await send(env, tgId, `✅ Ticket #${t.id} delivered.`);
  }

  if (cmd === "reject") {
    const t = /^\d+$/.test(arg) ? await getTicket(env, Number(arg)) : null;
    if (!t) return await send(env, tgId, "Usage: /reject 112");
    t.status = "rejected";
    await saveTicket(env, t);
    await closePending(env, t.id);
    await send(env, t.tg_id, "❌ Payment verify nahi ho payi. Owner se baat karein.");
    return await send(env, tgId, `Rejected #${t.id}.`);
  }

  if (cmd === "say" || cmd === "r" || cmd === "reply") {
    const t = /^\d+$/.test(arg) ? await getTicket(env, Number(arg)) : null;
    if (!t) return await send(env, tgId, "Usage: /say 112 aapka message");
    await send(env, t.tg_id, `👨‍💻 <b>Owner reply</b> (Ticket #${t.id}):\n${esc(rest) || "(khaali)"}`);
    return await send(env, tgId, "Bhej diya.");
  }

  if (cmd === "broadcast") {
    const oid = await ownerId(env);
    const body = text.trim().split(/\s+/).slice(1).join(" ");
    if (!body) return await send(env, tgId, "Usage: /broadcast message");
    const users = (await getJSON(env, K.users, [])).filter((x) => Number(x) !== Number(oid));
    let ok = 0;
    for (const uid of users.slice(-60)) {
      const r = await send(env, uid, `📢 ${esc(body)}`);
      if (r && r.ok) ok++;
    }
    return await send(env, tgId, `Broadcast ${ok} users ko chala.`);
  }

  if (cmd === "pause") {
    const c = await cfg(env);
    c.paused = "1";
    c.paused_at = Date.now();
    await saveCfg(env, c);
    return await send(env, tgId, "⏸ Bot paused.");
  }
  if (cmd === "resume") {
    const c = await cfg(env);
    c.paused = "0";
    await saveCfg(env, c);
    return await send(env, tgId, "▶️ Bot live.");
  }

  if (cmd === "gtest") {
    const needle = /^\d+\.\d{2}$/.test(arg) ? arg : "0.00";
    await send(env, tgId, `🔍 Gmail check chalu… (amount: <code>${needle}</code>)`);
    const r = await gmailScan(env, needle, 5);
    const lines = [
      `<b>Gmail IMAP test</b>`,
      `stage: <code>${r.stage}</code>`,
      `login/mailbox: ${r.stage === "creds" ? "❌" : r.ok || r.stage === "done" ? "✅" : "…"}`,
      `query: <code>${esc(r.query || "-")}</code>`,
      `mails mile: ${r.uids.length}`,
    ];
    if (r.error) lines.push(`error: <code>${esc(r.error)}</code>`);
    for (const c of (r.checked || []).slice(0, 4)) {
      lines.push(
        `\n#${c.uid} ${c.ok ? "✅ match" : "❌"}\n  from: ${esc(c.from || "-")}\n  subj: ${esc(c.subject || "-")}\n  amount=${c.hasAmount} credit=${c.isCredit} debit=${c.isDebit} bank=${c.bank}`
      );
    }
    if (r.ok && r.best) lines.push(`\n✅ Auto-verify ready. Ticket claim id: <code>${r.best.id}</code>`);
    return await send(env, tgId, lines.join("\n"));
  }

  if (cmd === "kb") {
    const cat = KB.categories[arg];
    if (!cat) return await send(env, tgId, "Categories: " + Object.keys(KB.categories).join(", "));
    const body = [cat.label, "<b>Free checks</b>\n" + cat.free_checks.map((x) => `• ${x}`).join("\n"), "<b>Likely</b>\n" + cat.likely.map((x) => `• ${x}`).join("\n"), "<b>Basic</b>\n" + (cat.plan_basic_text || "")].join("\n\n");
    return await send(env, tgId, body.slice(0, 3900));
  }

  return await send(env, tgId, OWNER_HELP);
}

/* ------------------------------------------------- payment auto-verify -- */
/**
 * Looks for the ticket's exact amount (paise included) in bank credit alerts.
 * Returns {id, via} when found, or null.
 *
 * Right now the cloud deployment has no inbox credentials, so this returns
 * null and every proof goes to the owner approval card. Set GMAIL_USER +
 * GMAIL_APP_PASSWORD and implement the IMAP check here to make it automatic.
 */
async function findPayment(env, t) {
  if (env.GMAIL_USER && env.GMAIL_APP_PASSWORD) {
    try {
      const hit = await findGmailCredit(env, t);
      if (hit) return hit;
    } catch (e) {
      console.log("gmail check failed", String(e).slice(0, 300));
    }
  }
  return null;
}

/* ------------------------------------------- IMAP (cloudflare:sockets) -- */
/* Cloudflare Worker me Node ka net nahi hota, lekin cloudflare:sockets se
   raw TLS khul jata hai — isi se Gmail IMAP (993) chalta hai. */

let _socksConnect = null;
async function socksConnect(address, opts) {
  if (!_socksConnect) _socksConnect = (await import("cloudflare:sockets")).connect;
  return _socksConnect(address, opts);
}

function imapQuote(s) {
  return '"' + String(s).replace(/[\\"]/g, (m) => "\\" + m) + '"';
}

class Imap {
  constructor(socket) {
    this.sock = socket;
    this.writer = socket.writable.getWriter();
    this.reader = socket.readable.getReader();
    this.buf = new Uint8Array(0);
    this.enc = new TextEncoder();
    this.dec = new TextDecoder();
    this.n = 0;
  }
  async _pull() {
    const { value, done } = await this.reader.read();
    if (done) throw new Error("imap: connection band ho gaya");
    if (!value || !value.length) return;
    const nb = new Uint8Array(this.buf.length + value.length);
    nb.set(this.buf, 0);
    nb.set(value, this.buf.length);
    this.buf = nb;
  }
  _text() {
    return this.dec.decode(this.buf);
  }
  _cut(text, upto) {
    this.buf = this.enc.encode(text.slice(upto));
  }
  async _need(n, timeout) {
    const t0 = Date.now();
    while (this.buf.length < n) {
      if (Date.now() - t0 > timeout) throw new Error("imap: literal timeout");
      await this._pull();
    }
    const out = this.buf.slice(0, n);
    this.buf = this.buf.slice(n);
    return out;
  }
  async send(line) {
    await this.writer.write(this.enc.encode(line + "\r\n"));
  }
  /** Ek command bhej kar tag ka status aur us se pehle ka poora text deta hai. */
  async cmd(line, timeout = 20000) {
    const tag = "T" + ++this.n;
    await this.send(tag + " " + line);
    const re = new RegExp("^" + tag + " (OK|NO|BAD)", "m");
    const t0 = Date.now();
    for (;;) {
      const text = this._text();
      const m = text.match(re);
      if (m) {
        this._cut(text, m.index + m[0].length);
        return { st: m[1], text: text.slice(0, m.index) };
      }
      if (Date.now() - t0 > timeout) throw new Error("imap: timeout (" + line.split(/\s/)[0] + ")");
      await this._pull();
    }
  }
  /** UID FETCH — headers + thoda body, dono literals ke roop me. */
  async fetch(uid, timeout = 25000) {
    const tag = "T" + ++this.n;
    await this.send(
      tag + " UID FETCH " + uid + " (BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)] BODY.PEEK[TEXT]<0.6000>)"
    );
    const tagRe = new RegExp("^" + tag + " (OK|NO|BAD)[^\\r\\n]*", "m");
    const lits = [];
    let status = "NO";
    const t0 = Date.now();
    for (;;) {
      const text = this._text();
      const tm = text.match(tagRe);
      const lm = text.match(/\{(\d+)\}\r\n/);
      if (tm && (!lm || lm.index > tm.index)) {
        this._cut(text, tm.index + tm[0].length);
        status = tm[1];
        break;
      }
      if (lm) {
        this._cut(text, lm.index + lm[0].length);
        lits.push(this.dec.decode(await this._need(Number(lm[1]), timeout)));
        continue;
      }
      if (Date.now() - t0 > timeout) throw new Error("imap: fetch timeout");
      await this._pull();
    }
    return { status, head: lits[0] || "", body: lits[1] || "" };
  }
  close() {
    try {
      this.writer.close();
    } catch (e) {}
    try {
      this.sock.close();
    } catch (e) {}
  }
}

const BANK_RE =
  /(kotak|hdfc|icici|axis|state bank|\bsbi\b|yes bank|idfc|indusind|punjab national|bank of baroda|canara|union bank|paytm|phonepe|google pay|gpay|airtel payments|upi|razorpay|bharatpe|skillcraft|youpi)/i;
const CREDIT_RE = /(credited|credit of|has been credited|received|deposited|added to|money received|payment received)/i;
const DEBIT_RE = /(debited|debit of|has been debited|withdrawn|withdrawal|\bspent\b|paid to|sent to|transferred to)/i;

/** Quoted-printable / HTML ko ek plain line me badal deta hai. */
function flatten(raw) {
  return String(raw)
    .replace(/=\r?\n/g, "")
    .replace(/=([0-9A-F]{2})/gi, (_, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/(\d),(?=\d)/g, "$1")
    .replace(/\s+/g, " ")
    .toLowerCase();
}

/**
 * Gmail me diye gaye amount (paise ke saath) ka credit alert dhoondhta hai.
 * Diagnose ke liye har stage ka natija bhi deta hai (owner /gtest ke liye).
 */
async function gmailScan(env, needle, limit = 6) {
  const user = String(env.GMAIL_USER || "").trim();
  const pass = String(env.GMAIL_APP_PASSWORD || "").replace(/\s+/g, "");
  const out = { ok: false, stage: "creds", error: "", uids: [], checked: [] };
  if (!user || !pass) {
    out.error = "GMAIL_USER / GMAIL_APP_PASSWORD bindings nahi hain";
    return out;
  }
  let im = null;
  try {
    out.stage = "tls";
    const conn = await socksConnect({ hostname: "imap.gmail.com", port: 993 }, { secureTransport: "on" });
    im = new Imap(conn);

    out.stage = "greeting";
    await im.cmd("CAPABILITY", 15000);

    out.stage = "login";
    const li = await im.cmd("LOGIN " + imapQuote(user) + " " + imapQuote(pass), 20000);
    if (li.st !== "OK") {
      out.error = "Gmail login fail — app password (16 letters) chahiye, account password nahi";
      return out;
    }

    out.stage = "mailbox";
    let sel = await im.cmd('SELECT "[Gmail]/All Mail"', 20000);
    if (sel.st !== "OK") sel = await im.cmd('SELECT "INBOX"', 20000);

    out.stage = "search";
    const q = needle + " newer_than:3d";
    const sr = await im.cmd("UID SEARCH X-GM-RAW " + imapQuote(q), 20000);
    const ids = (sr.text.match(/\* SEARCH([\d ]*)/) || [, ""])[1].trim();
    out.uids = ids ? ids.split(/\s+/).filter(Boolean) : [];
    out.query = q;

    out.stage = "fetch";
    for (const uid of out.uids.slice(-limit)) {
      const f = await im.fetch(uid);
      const all = flatten(f.head + " " + f.body);
      const row = {
        uid,
        hasAmount: all.includes(needle),
        isCredit: CREDIT_RE.test(all),
        isDebit: DEBIT_RE.test(all),
        bank: BANK_RE.test(all),
        subject: (f.head.match(/^Subject:(.*)$/im) || [, ""])[1].trim().slice(0, 80),
        from: (f.head.match(/^From:(.*)$/im) || [, ""])[1].trim().slice(0, 80),
      };
      row.ok = row.hasAmount && row.isCredit && !row.isDebit && row.bank;
      out.checked.push(row);
      if (row.ok) {
        out.ok = true;
        out.best = { id: "gm:" + uid, via: "gmail", from: row.from, subject: row.subject };
        break;
      }
    }
    out.stage = "done";
    return out;
  } catch (e) {
    out.error = String((e && e.message) || e).slice(0, 200);
    return out;
  } finally {
    try {
      if (im) {
        await im.cmd("LOGOUT", 5000);
        im.close();
      }
    } catch (e) {}
  }
}

async function findGmailCredit(env, t) {
  const needle = (Number(t.amount_paise) / 100).toFixed(2);
  const r = await gmailScan(env, needle, 5);
  return r.ok ? r.best : null;
}

/* ------------------------------------------------------------------ main */
export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (request.method === "GET" && (url.pathname === "/" || url.pathname === "/health" || url.pathname === "/ping")) {
      return json({ ok: true, bot: "youpi-support", ts: nowIso(), uptime: "cloudflare" });
    }
    if (request.method === "POST" && url.pathname === "/tg") {
      if (env.WEBHOOK_SECRET) {
        const got = request.headers.get("x-telegram-bot-api-secret-token");
        if (got !== env.WEBHOOK_SECRET) return new Response("forbidden", { status: 403 });
      }
      let upd;
      try {
        upd = await request.json();
      } catch (e) {
        return new Response("bad json", { status: 400 });
      }
      ctx.waitUntil(handleUpdate(env, upd));
      return new Response("ok");
    }
    if (request.method === "POST" && url.pathname === "/setup") {
      const r = await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/setWebhook`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          url: url.origin + "/tg",
          secret_token: env.WEBHOOK_SECRET,
          allowed_updates: ["message", "callback_query"],
          drop_pending_updates: false,
        }),
      });
      return json(await r.json());
    }
    if (request.method === "GET" && url.pathname === "/me") {
      const r = await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/getMe`);
      return json(await r.json());
    }
    // Gmail auto-verify diagnostic (secret protected): /gmail-test?amount=2000.96
    if ((request.method === "GET" || request.method === "POST") && url.pathname === "/gmail-test") {
      if (env.WEBHOOK_SECRET && request.headers.get("x-telegram-bot-api-secret-token") !== env.WEBHOOK_SECRET) {
        return new Response("forbidden", { status: 403 });
      }
      const amount = url.searchParams.get("amount") || "0.00";
      const r = await gmailScan(env, amount, Number(url.searchParams.get("limit") || 5));
      return json(r);
    }
    return new Response("YouPI support bot", { status: 200 });
  },
};
