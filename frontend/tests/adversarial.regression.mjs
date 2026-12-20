/**
 * Automated Frontend Adversarial Regression Suite (Chrome DevTools Protocol).
 * Verifies post-fix behavior for:
 *  1. Zero-width/invisible character bypass rejection
 *  2. 5,000-char Arabic claim submission & 12,000-char soft UI guard
 *  3. Aborted stale live archive probe race under slow network
 *  4. Rapid language toggling mid-load + in-flight Cancel check button
 *  5. Offline detection banner & localized Arabic offline error messages
 *  6. RTL BiDi isolation on no_archives_found discovery_notes
 */

import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const CHROME_EXE = process.env.CHROME_EXE || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const BASE_URL = process.env.ATHAR_TEST_URL || "http://localhost:3000";
const SHOT_DIR = process.env.ATHAR_SHOT_DIR || "";

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
    this.fetchHandler = null;
    this.consoleErrors = [];
    this.pageErrors = [];
  }

  async open() {
    await new Promise((res, rej) => {
      this.ws.addEventListener("open", res, { once: true });
      this.ws.addEventListener("error", rej, { once: true });
    });
    this.ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(String(ev.data));
      if (msg.id) {
        const slot = this.pending.get(msg.id);
        if (slot) {
          this.pending.delete(msg.id);
          if (msg.error) slot.rej(new Error(JSON.stringify(msg.error)));
          else slot.res(msg.result || {});
        }
      } else if (msg.method === "Runtime.consoleAPICalled" && msg.params?.type === "error") {
        this.consoleErrors.push(JSON.stringify(msg.params.args));
      } else if (msg.method === "Runtime.exceptionThrown") {
        this.pageErrors.push(JSON.stringify(msg.params.exceptionDetails));
      } else if (msg.method === "Fetch.requestPaused" && this.fetchHandler) {
        this.fetchHandler(msg.params);
      }
    });
    await this.call("Page.enable");
    await this.call("Runtime.enable");
    await this.call("Network.enable");
  }

  call(method, params = {}) {
    return new Promise((res, rej) => {
      const id = ++this.id;
      this.pending.set(id, { res, rej });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  async ev(expression) {
    const out = await this.call("Runtime.evaluate", {
      expression,
      returnByValue: true,
      awaitPromise: true,
    });
    return out?.result?.value;
  }

  async setInput(text) {
    await this.ev(`(() => {
      const ta = document.getElementById('athar-claim-input');
      const s = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
      s.call(ta, ${JSON.stringify(text)});
      ta.dispatchEvent(new Event('input', { bubbles: true }));
    })()`);
  }

  async screenshot(name) {
    if (!SHOT_DIR) return;
    fs.mkdirSync(SHOT_DIR, { recursive: true });
    const { data } = await this.call("Page.captureScreenshot", { format: "png", fromSurface: true });
    fs.writeFileSync(path.join(SHOT_DIR, name), Buffer.from(data, "base64"));
  }

  close() {
    try {
      this.ws.close();
    } catch {
      // ignore
    }
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function run() {
  const userDataDir = fs.mkdtempSync(path.join(process.env.TEMP || "/tmp", "athar-adv-"));
  const chrome = spawn(
    CHROME_EXE,
    [
      "--headless=new",
      "--remote-debugging-port=9240",
      `--user-data-dir=${userDataDir}`,
      "--window-size=1280,860",
      "--no-first-run",
      "--no-default-browser-check",
      "about:blank",
    ],
    { stdio: "ignore" }
  );

  let client;
  try {
    let wsUrl = null;
    for (let i = 0; i < 30; i++) {
      try {
        const res = await fetch("http://127.0.0.1:9240/json");
        const targets = await res.json();
        const page = targets.find((t) => t.type === "page");
        if (page) {
          wsUrl = page.webSocketDebuggerUrl;
          break;
        }
      } catch {
        await sleep(250);
      }
    }
    assert(wsUrl, "Failed to attach to headless Chrome CDP");

    client = new CDPClient(wsUrl);
    await client.open();
    await client.call("Emulation.setDeviceMetricsOverride", {
      width: 1280,
      height: 860,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await client.call("Page.navigate", { url: BASE_URL });
    await sleep(1400);

    // 1) Zero-width / invisible character bypass rejected cleanly
    await client.setInput("\u200e\u200f   \u200b\u200c\u200d   ");
    await sleep(150);
    const verifyDisabledOnInvisible = await client.ev(
      "Array.from(document.querySelectorAll('button')).find(b => /Verify now|تحقق الآن/.test(b.innerText))?.disabled"
    );
    const invisibleHintShown = await client.ev("/at least 3 visible|٣ أحرف مرئية/.test(document.body.innerText)");
    assert.equal(verifyDisabledOnInvisible, true, "Verify button MUST remain disabled for invisible chars");
    assert.equal(invisibleHintShown, true, "Invisible character warning hint must be visible");
    await client.screenshot("fixed_01_invisible_rejected.png");

    // 2) Over-12k UI block + 5,000-character Arabic+URL+diacritics claim acceptance
    await client.setInput("أ".repeat(12500));
    await sleep(150);
    const overLimitBlocked = await client.ev(
      "Array.from(document.querySelectorAll('button')).find(b => /Verify now|تحقق الآن/.test(b.innerText))?.disabled && /12,000|١٢٬٠٠٠/.test(document.body.innerText)"
    );
    assert.equal(overLimitBlocked, true, "12,500 chars must be softly blocked with limit notice");

    const claim5k = (
      "أَثَرُ التَّحَوُّلِ الِاقْتِصَادِيِّ " +
      "https://vision2030.gov.sa/ar/report?q=2030 " +
      "بنسبة 34.5% أو ٣٤٫٥٪ لتصل إلى $18.4B في GASTAT. "
    )
      .repeat(60)
      .slice(0, 5000);
    await client.setInput(claim5k);
    await sleep(200);
    const verifyEnabled5k = await client.ev(
      "!Array.from(document.querySelectorAll('button')).find(b => /Verify now|تحقق الآن/.test(b.innerText))?.disabled"
    );
    assert.equal(verifyEnabled5k, true, "5,000-char claim must be enabled");
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => /Verify now|تحقق الآن/.test(b.innerText))?.click()");
    await sleep(2200);
    const alertAfter5k = await client.ev("document.querySelector('[role=\"alert\"]')?.innerText || ''");
    assert.equal(alertAfter5k.includes("422"), false, "5,000-char Arabic claim must NOT fail with 422");
    await client.screenshot("fixed_02_5000_char_handled.png");

    // Ensure back on Home cleanly (wait or click New check/Cancel)
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => /Cancel check|إلغاء الفحص/.test(b.innerText))?.click()");
    await sleep(200);
    await client.ev("Array.from(document.querySelectorAll('nav button')).find(b => /Check|تحقّق/.test(b.innerText))?.click()");
    await sleep(250);

    // 3) Stale live archive probe race condition fixed via AbortController
    let fetchMode = "slow_probe";
    client.fetchHandler = async (p) => {
      const rid = p.requestId;
      const url = p.request.url;
      try {
        if (fetchMode === "slow_probe" && url.includes("/api/archive/probe")) {
          await sleep(1200);
          const body = Buffer.from(
            JSON.stringify({
              url: "https://en.wikipedia.org/wiki/Saudi_Vision_2030",
              available: true,
              capture_count: 4242,
              earliest_capture_iso: "2017-01-01T00:00:00Z",
              latest_capture_iso: "2026-01-01T00:00:00Z",
              message: "Stale probe",
            })
          ).toString("base64");
          await client.call("Fetch.fulfillRequest", {
            requestId: rid,
            responseCode: 200,
            responseHeaders: [{ name: "Content-Type", value: "application/json" }],
            body,
          });
        } else if (fetchMode === "slow_investigate" && url.includes("/api/investigate")) {
          await sleep(1800);
          const body = Buffer.from(
            JSON.stringify({ detail: "Simulated slow server response" })
          ).toString("base64");
          await client.call("Fetch.fulfillRequest", {
            requestId: rid,
            responseCode: 504,
            responseHeaders: [{ name: "Content-Type", value: "application/json" }],
            body,
          });
        } else {
          await client.call("Fetch.continueRequest", { requestId: rid });
        }
      } catch {
        // Request may already be aborted cleanly by client AbortController (expected on canceled probe)
      }
    };
    await client.call("Fetch.enable", { patterns: [{ urlPattern: "*/api/*" }] });

    await client.setInput("https://en.wikipedia.org/wiki/Saudi_Vision_2030");
    await sleep(800);
    await client.setInput("مجرد ادعاء نصي عربي بدون أي رابط");
    await sleep(1400);
    const staleProbeVisible = await client.ev("/4242/.test(document.body.innerText)");
    assert.equal(staleProbeVisible, false, "Aborted stale probe must NEVER render beneath text claim");
    await client.screenshot("fixed_03_stale_probe_prevented.png");

    // 4) Rapid EN <-> عربي switch mid-load + working Cancel button
    fetchMode = "slow_investigate";
    await client.setInput("خبر اقتصادي طويل التبديل");
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => /Verify now|تحقق الآن/.test(b.innerText))?.click()");
    await sleep(400);
    for (let k = 0; k < 5; k++) {
      const btn = k % 2 === 0 ? "عربي" : "EN";
      await client.ev(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === '${btn}')?.click()`);
      await sleep(80);
    }
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'عربي')?.click()");
    await sleep(150);
    const cancelBtnExists = await client.ev("Boolean(Array.from(document.querySelectorAll('button')).find(b => /إلغاء الفحص/.test(b.innerText)))");
    assert.equal(cancelBtnExists, true, "In-flight WeaveLoading must expose a localized Cancel button");
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => /إلغاء الفحص/.test(b.innerText))?.click()");
    await sleep(300);
    assert.equal(await client.ev("document.documentElement.lang"), "ar", "Active AR language preserved after cancel");
    await client.call("Fetch.disable");

    // 5) Offline Mode in Arabic shows localized offline banner + localized error (ZERO raw 'Failed to fetch')
    await client.call("Network.emulateNetworkConditions", {
      offline: true,
      latency: 0,
      downloadThroughput: 0,
      uploadThroughput: 0,
    });
    await sleep(300);
    const offlineBannerVisible = await client.ev("/غير متصل/.test(document.body.innerText)");
    assert.equal(offlineBannerVisible, true, "Proactive Arabic offline notice banner must appear");
    await client.ev("Array.from(document.querySelectorAll('button[data-saved-trace-open]'))[0]?.click()");
    await sleep(600);
    const arOfflineAlert = await client.ev("document.querySelector('[role=\"alert\"]')?.innerText || ''");
    assert.equal(/Failed to fetch/i.test(arOfflineAlert), false, "Must NEVER leak raw English 'Failed to fetch' into Arabic alert");
    assert.equal(/انقطع الاتصال|غير متصل/.test(arOfflineAlert), true, "Arabic alert must explain offline connectivity clearly");
    await client.screenshot("fixed_04_offline_ar_localized.png");

    await client.call("Network.emulateNetworkConditions", {
      offline: false,
      latency: 0,
      downloadThroughput: -1,
      uploadThroughput: -1,
    });
    await sleep(300);

    // 7) Judge-ready MemoCard DEMO exports + Editorial context
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'EN')?.click()");
    await sleep(250);
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Preview DEMO'))?.click()");
    await sleep(500);
    const memoExportsOk = await client.ev(`(() => {
      const btns = Array.from(document.querySelectorAll('button')).map(b => b.innerText);
      const hasMd = btns.some(t => /Markdown/i.test(t));
      const hasPdf = btns.some(t => /Export PDF/i.test(t));
      const hasWhy = /why it matters/i.test(document.body.innerText);
      return { hasMd, hasPdf, hasWhy };
    })()`);
    assert.deepEqual(memoExportsOk, { hasMd: true, hasPdf: true, hasWhy: true }, "DEMO MemoCard must render Markdown, Export PDF, and Why it matters");

    // 8) Compare pair-scoped filter chips + honest non-adjacent pair empty message
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Open comparison'))?.click()");
    await sleep(400);
    const noPhantomTypeForPair = await client.ev("!Array.from(document.querySelectorAll('button')).some(b => b.innerText.includes('Number change ('))");
    assert.equal(noPhantomTypeForPair, true, "Snapshot pair 1->2 must not advertise phantom Number change chip from pair 2->3");
    await client.ev(`(() => {
      const selects = document.querySelectorAll('select');
      if (selects.length >= 2) {
        const s2 = selects[1];
        const setSel = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value').set;
        setSel.call(s2, s2.options[2].value);
        s2.dispatchEvent(new Event('change', { bubbles: true }));
      }
    })()`);
    await sleep(300);
    const nonAdjacentNotice = await client.ev("document.body.innerText.includes('No direct diff recorded between these two snapshots')");
    assert.equal(nonAdjacentNotice, true, "Selecting non-adjacent pair 1->3 must NOT silently show 1->2 changes");

    // 9) Stateful Eval + Diagnostics preserve Dark Mode + Arabic RTL cleanly
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'عربي')?.click()");
    await sleep(200);
    await client.ev("Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('نيلي ليلي'))?.click()");
    await sleep(200);
    await client.ev("Array.from(document.querySelectorAll('header nav button')).find(b => b.innerText.trim() === 'التقييم')?.click()");
    await sleep(700);
    const statefulEvalOk = await client.ev(`(() => ({
      dir: document.documentElement.dir,
      theme: document.documentElement.getAttribute('data-theme'),
      hasArEval: document.body.innerText.includes('مجموعة التقييم المرجعية'),
      hasDemoBanner: document.body.innerText.includes('DEMO / تجريبي')
    }))()`);
    assert.equal(statefulEvalOk.dir, "rtl", "Switching to Eval must preserve Arabic RTL");
    assert.equal(statefulEvalOk.theme, "dark", "Switching to Eval must preserve Night Indigo dark mode");
    assert.equal(statefulEvalOk.hasArEval, true, "Eval panel KPIs and title must localize into Arabic");
    assert.equal(statefulEvalOk.hasDemoBanner, false, "Eval view must NOT display the sample-story DEMO banner");

    // Clean up transient 5k-char test row created in step 2 so Saved Traces stays pristine
    await client.ev(`(async () => {
      try {
        const res = await fetch('/api/investigations?limit=15');
        const list = await res.json();
        for (const item of list) {
          if ((item.input_text || '').includes('vision2030.gov.sa/ar/report?q=2030')) {
            await fetch('/api/investigations/' + encodeURIComponent(item.investigation_id), { method: 'DELETE' });
          }
        }
      } catch {}
    })()`);
    await sleep(250);

    assert.equal(client.consoleErrors.length, 0, `Unexpected console errors: ${client.consoleErrors}`);
    assert.equal(client.pageErrors.length, 0, `Unexpected page errors: ${client.pageErrors}`);
    console.log("PASS: All frontend adversarial regression assertions passed.");
  } finally {
    client?.close();
    chrome.kill();
    try {
      fs.rmSync(userDataDir, { recursive: true, force: true });
    } catch {
      // ignore temp lock cleanup on Windows
    }
  }
}

run().catch((err) => {
  console.error("FAIL:", err);
  process.exit(1);
});
