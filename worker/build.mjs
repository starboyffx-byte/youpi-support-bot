// Build: kb.json ko worker.js ke andar inline karke dist.js banata hai.
// Cloudflare par yahi dist.js upload hota hai (wrangler ki zaroorat nahi).
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..");

const kb = JSON.parse(readFileSync(join(root, "kb.json"), "utf8"));
const src = readFileSync(join(here, "worker.js"), "utf8");

if (!src.includes("__KB_JSON__")) {
  console.error("worker.js me __KB_JSON__ placeholder nahi mila");
  process.exit(1);
}

// HTML parse_mode ke liye kb.json me raw "&" allowed nahi hai
const rawAmp = JSON.stringify(kb).match(/&/g);
if (rawAmp) {
  console.warn(`warning: kb.json me ${rawAmp.length} "&" hain — Telegram HTML error de sakta hai`);
}

const out = src.replace("__KB_JSON__", JSON.stringify(kb));
writeFileSync(join(here, "dist.js"), out);
console.log(`built worker/dist.js  (${(out.length / 1024).toFixed(0)} KB, ${Object.keys(kb).length} kb keys)`);
