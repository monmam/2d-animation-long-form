// Bridge to a signed-in ChatGPT or Claude web tab.
// Order of attempts: DOM injection (scripting) -> keyboard via debugger -> caller falls back to manual copy/paste.
// Everything the page returns is DATA: callers must validate it, never execute it.
import { assistantResponseSelector, providerDetails } from "./providers.mjs";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---- functions that run INSIDE the claude.ai page (must be self-contained; work with English and Thai UI) ----
function pageHasEditor(provider) {
  if (provider === "chatgpt") {
    const visible = (e) => !!(e && e.getClientRects().length);
    const signIn = [...document.querySelectorAll("button,a")].some((e) =>
      visible(e) && /^(log in|sign up|เข้าสู่ระบบ|สมัครสมาชิก)$/i.test((e.innerText || e.getAttribute("aria-label") || "").trim()));
    const account = document.querySelector('[data-testid="accounts-settings-button"], [data-testid="profile-button"], button[aria-label*="profile" i]');
    if (signIn && !visible(account)) return false;
  } else if (/\/(login|logout)/.test(location.pathname)) return false;
  return !!document.querySelector('#prompt-textarea, div[contenteditable="true"], textarea');
}
function pagePaste(text, provider) {
  const ed = document.querySelector('#prompt-textarea, div[contenteditable="true"], textarea');
  if (!ed) return "noeditor";
  ed.focus();
  if (ed instanceof HTMLTextAreaElement || ed instanceof HTMLInputElement) {
    const proto = ed instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(ed, text);
    ed.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
  } else {
    document.execCommand("selectAll"); document.execCommand("insertText", false, text);
  }
  return "ok";
}
function pageSend(provider) {
  const RE = /send|submit|ส่ง/i;
  const preferred = provider === "chatgpt" ? document.querySelector('[data-testid="send-button"]') : null;
  const btns = [...document.querySelectorAll("button")].filter((b) => !b.disabled && RE.test(`${b.getAttribute("aria-label") || ""} ${b.getAttribute("data-testid") || ""}`));
  const b = (preferred && !preferred.disabled ? preferred : null) || btns[btns.length - 1] || document.querySelector('fieldset button[type="submit"]');
  if (!b || b.disabled) return "nobutton";
  b.click(); return "ok";
}
function pageFocus(provider) {
  const ed = document.querySelector('#prompt-textarea, div[contenteditable="true"], textarea');
  if (!ed) return false; ed.focus(); return true;
}
function pageRead(provider, responseSelector) {
  const stopLabel = /^(stop generating|stop streaming|stop response|stop|หยุดสร้างคำตอบ|หยุดการสร้าง|หยุด)$/i;
  const stopBtn = [...document.querySelectorAll("button")].some((b) =>
    b.getClientRects().length && (
      b.getAttribute("data-testid") === "stop-button" ||
      stopLabel.test((b.getAttribute("aria-label") || "").trim())
    ));
  const m = document.querySelectorAll(responseSelector);
  const last = m[m.length - 1];
  const flag = last && (last.getAttribute("data-is-streaming") === "true" || last.getAttribute("aria-busy") === "true");
  const pres = last ? [...last.querySelectorAll("pre")].map((x) => x.textContent).filter((x) => /#\s*BEGIN/.test(x)) : [];
  const signIn = provider === "chatgpt" && [...document.querySelectorAll("button,a")].some((e) =>
    e.getClientRects().length && /^(log in|sign up|เข้าสู่ระบบ|สมัครสมาชิก)$/i.test((e.innerText || e.getAttribute("aria-label") || "").trim()));
  return { streaming: stopBtn || !!flag, text: last ? last.innerText : "", pres, login: signIn || (provider !== "chatgpt" && /\/(login|logout)/.test(location.pathname)) };
}
function pageEnsureIncognito() {
  if (/incognito/i.test(location.search + location.pathname)) return "url";
  const RE = /incognito|ไม่ระบุตัวตน|ชั่วคราว/i;
  const b = [...document.querySelectorAll("button,a")].find((x) => RE.test(x.getAttribute("aria-label") || ""));
  if (!b) return "none";
  b.click(); return "clicked";
}
function pageIsLogin() { return /\/(login|logout)/.test(location.pathname); }
function pageTemporaryActive() {
  const visible = (e) => !!(e && e.getClientRects().length);
  try {
    const url = new URL(location.href);
    if (url.searchParams.get("temporary-chat") === "true" || url.searchParams.get("temporary_chat") === "true") return true;
  } catch (e) { /* ignore malformed URL */ }
  const controls = [...document.querySelectorAll('button,[role="button"],[role="status"],[data-testid*="temporary" i],[aria-label*="temporary" i]')].filter(visible);
  if (controls.some((e) => /turn off|disable|exit temporary|ปิด.*ชั่วคราว|ออกจาก.*ชั่วคราว/i.test(`${e.getAttribute("aria-label") || ""} ${e.getAttribute("title") || ""} ${e.innerText || ""}`))) return true;
  if (controls.some((e) => /temporary|ชั่วคราว/i.test(`${e.getAttribute("aria-label") || ""} ${e.getAttribute("title") || ""}`) &&
    (e.getAttribute("aria-pressed") === "true" || e.getAttribute("data-state") === "on"))) return true;
  if (controls.some((e) => /temporary-chat-(banner|indicator|status)/i.test(e.getAttribute("data-testid") || "") && /temporary|ชั่วคราว/i.test(e.innerText || ""))) return true;
  return [...document.querySelectorAll('[role="status"],[role="banner"],h1,h2,[data-testid*="temporary-chat" i]')].some((e) =>
    visible(e) && !e.closest("button,[role=button],[role=menuitem]") && /temporary chat|แชทชั่วคราว/i.test((e.innerText || e.getAttribute("aria-label") || "").trim()));
}
function pageClickTemporary(menuOnly = false) {
  const visible = (e) => !!(e && e.getClientRects().length);
  try {
    const url = new URL(location.href);
    if (url.searchParams.get("temporary-chat") === "true" || url.searchParams.get("temporary_chat") === "true") return "active";
  } catch (e) { /* ignore malformed URL */ }
  const active = [...document.querySelectorAll('button,[role="button"]')].some((e) =>
    visible(e) && /turn off|disable|exit temporary|ปิด.*ชั่วคราว|ออกจาก.*ชั่วคราว/i.test(`${e.getAttribute("aria-label") || ""} ${e.getAttribute("title") || ""}`));
  if (active) return "active";
  const clickables = [...document.querySelectorAll('button,[role="button"],[role="menuitem"],[role="menuitemradio"],[role="option"]')]
    .filter((e) => visible(e) && !e.disabled && e.getAttribute("aria-disabled") !== "true");
  const labels = (e) => [e.getAttribute("aria-label"), e.getAttribute("title"), e.innerText].filter(Boolean).map((s) => s.replace(/\s+/g, " ").trim());
  const exactTemporary = (e) => labels(e).some((s) => /^(temporary|temporary chat|start temporary chat|turn on temporary chat|แชทชั่วคราว|เริ่มแชทชั่วคราว)$/i.test(s));
  const inMenu = (e) => !!e.closest('[role="menu"],[role="listbox"],[role="dialog"],[data-radix-popper-content-wrapper]');
  const candidates = clickables.filter((e) => exactTemporary(e) && (!menuOnly || inMenu(e) || /menuitem|option/.test(e.getAttribute("role") || "")));
  candidates.sort((a, b) => Number(inMenu(b) || /menuitem|option/.test(b.getAttribute("role") || "")) - Number(inMenu(a) || /menuitem|option/.test(a.getAttribute("role") || "")));
  if (!candidates.length) return "missing";
  candidates[0].click();
  return "clicked";
}
function pageChooseTemporaryPersonalization() {
  const visible = (e) => !!(e && e.getClientRects().length);
  const controls = [...document.querySelectorAll('button,[role="button"],[role="radio"],[role="option"],[role="menuitem"]')].filter(visible);
  const label = (e) => `${e.getAttribute("aria-label") || ""} ${e.innerText || ""}`.replace(/\s+/g, " ").trim();
  const option = controls.find((e) => /^(unpersonalized|continue without personalization|ไม่ปรับตามข้อมูลส่วนบุคคล|ไม่ปรับตามความชอบ)$/i.test(label(e)) ||
    [/unpersonalized/i, /ไม่ปรับตามข้อมูลส่วนบุคคล/i, /ไม่ปรับตามความชอบ/i].some((re) => re.test(e.getAttribute("aria-label") || e.innerText || "")));
  if (option) { option.click(); return "selected"; }
  const dialogs = [...document.querySelectorAll('[role="dialog"],[role="menu"],[role="listbox"]')].filter(visible);
  if (dialogs.some((e) => /personalized/i.test(e.innerText || "") && /unpersonalized/i.test(e.innerText || ""))) return "choice-required";
  return "none";
}

async function run(tabId, func, args = []) {
  const [r] = await chrome.scripting.executeScript({ target: { tabId }, func, args });
  return r && r.result;
}

async function waitComplete(tab, provider, onStatus) {
  for (let i = 0; i < 60; i++) {
    const t = await chrome.tabs.get(tab.id);
    if (t.status === "complete") break; await sleep(500);
  }
  // Not signed in: give the user up to 5 minutes to sign in in that tab.
  let warned = false;
  for (let i = 0; i < 600; i++) {
    if (await run(tab.id, pageHasEditor, [provider])) return;
    if (!warned && i > 6) {
      warned = true;
      onStatus(`Sign in to ${providerDetails(provider).label} in the opened tab, then wait...`);
      try { await chrome.tabs.update(tab.id, { active: true }); } catch (e) { /* ignore */ }
      if (tab.windowId != null) try { await chrome.windows.update(tab.windowId, { focused: true }); } catch (e) { /* ignore */ }
    }
    await sleep(500);
  }
  throw new Error(`MANUAL: ${providerDetails(provider).label} editor not found (not signed in?)`);
}

export async function providerStatus(provider) {
  const tabs = await chrome.tabs.query({ url: providerDetails(provider).match });
  return tabs.length ? "open" : "closed";
}

/** Open a fresh conversation in the selected signed-in web app. */
async function getTab(provider, disposable) {
  const details = providerDetails(provider);
  if (!disposable) {
    const [tab] = await chrome.tabs.query({ url: details.match });
    if (tab) {
      await chrome.tabs.update(tab.id, { url: details.url });
      return { ...tab, openedByVideomaker: false };
    }
  }
  const tab = await chrome.tabs.create({ url: details.url, active: false });
  return { ...tab, openedByVideomaker: true };
}

async function prepareTab(t, provider, onStatus) {
  const details = providerDetails(provider);
  await sleep(800);
  await waitComplete(t, provider, onStatus);
  if (details.temporary) {
    let enabled = false, warned = false, clickedToggle = false, clickedMenuItem = false;
    for (let i = 0; i < 240; i++) {
      if (await run(t.id, pageTemporaryActive)) { enabled = true; break; }
      if (!clickedToggle) {
        const result = await run(t.id, pageClickTemporary, [false]);
        clickedToggle = result === "clicked";
        if (result === "active") { enabled = true; break; }
      } else if (i > 3 && !clickedMenuItem) {
        const result = await run(t.id, pageClickTemporary, [true]);
        clickedMenuItem = result === "clicked";
        if (result === "active") { enabled = true; break; }
      }
      if (!warned && i > 8) {
        warned = true;
        onStatus("เปิดโหมด Temporary Chat ในแท็บ ChatGPT ก่อนส่งคำขอ...");
        try { await chrome.tabs.update(t.id, { active: true }); } catch (e) { /* ignore */ }
        if (t.windowId != null) try { await chrome.windows.update(t.windowId, { focused: true }); } catch (e) { /* ignore */ }
      }
      await sleep(500);
    }
    if (!enabled) throw new Error("MANUAL: เปิดหรือยืนยันโหมด Temporary Chat ของ ChatGPT ไม่ได้");
    onStatus("ChatGPT เปิด Temporary Chat แล้ว");
    await sleep(300);
    const personalization = await run(t.id, pageChooseTemporaryPersonalization);
    if (personalization === "choice-required") throw new Error("MANUAL: ต้องเลือก Unpersonalized ในหน้าต่าง Temporary Chat ก่อนส่งคำสั่ง");
  }
  if (provider === "claude") {
    const r = await run(t.id, pageEnsureIncognito);
    onStatus(r === "none" ? "Incognito chat option not found; continuing in a normal chat" : "Incognito chat on");
  }
  await sleep(600);
}

async function sendViaDebugger(tabId, text) {
  const target = { tabId };
  await chrome.debugger.attach(target, "1.3");
  try {
    if (!(await run(tabId, pageFocus))) throw new Error("MANUAL: no editor");
    await chrome.debugger.sendCommand(target, "Input.insertText", { text });
    for (const type of ["keyDown", "keyUp"])
      await chrome.debugger.sendCommand(target, "Input.dispatchKeyEvent",
        { type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, nativeVirtualKeyCode: 13, text: type === "keyDown" ? "\r" : undefined });
  } finally { try { await chrome.debugger.detach(target); } catch (e) { /* already detached */ } }
}

/** Ask the selected web assistant. Throws Error("MANUAL: ...") when automation can't work. */
export async function askAssistant(provider, prompt, onStatus = () => {}, own = false) {
  const details = providerDetails(provider);
  const disposable = own || details.freshTab === true;
  onStatus(`Opening ${details.label}...`);
  let tab;
  const followReplacement = (newId, oldId) => {
    if (tab?.id === oldId) tab.id = newId;
  };
  chrome.tabs.onReplaced.addListener(followReplacement);
  try {
    tab = await getTab(provider, disposable);
    await prepareTab(tab, provider, onStatus);
    const reply = await converse(tab, provider, prompt, onStatus);
    if (tab.openedByVideomaker) {
      try { await chrome.tabs.remove(tab.id); } catch { /* already closed */ }
    }
    return reply;
  } catch (error) {
    if (/No tab with id/i.test(error.message)) {
      throw new Error(`แท็บ ${details.label} หายไประหว่างทำงาน · กดลองอัตโนมัติอีกครั้ง`);
    }
    throw error;
  } finally {
    chrome.tabs.onReplaced.removeListener(followReplacement);
  }
}

async function converse(tab, provider, prompt, onStatus) {
  onStatus("Sending request...");
  let ok = (await run(tab.id, pagePaste, [prompt, provider])) === "ok";
  if (ok) { await sleep(700); ok = (await run(tab.id, pageSend, [provider])) === "ok"; }
  if (!ok) { onStatus("Using keyboard fallback..."); await sendViaDebugger(tab.id, prompt); }
  onStatus(`${providerDetails(provider).label} is writing...`);
  let last = "", stable = 0, seen = false;
  for (let i = 0; i < 360; i++) {            // up to ~12 min (long scripts)
    await sleep(2000);
    const r = await run(tab.id, pageRead, [provider, assistantResponseSelector(provider)]);
    if (!r) continue;
    if (r.text) seen = true;
    if (seen && !r.streaming && r.text === last) { if (++stable >= 3) return r.text + (r.pres && r.pres.length ? "\n" + r.pres.join("\n") : ""); } else stable = 0;
    last = r.text;
    onStatus(`${providerDetails(provider).label} is writing... (${last.length} chars)`);
  }
  throw new Error(`MANUAL: timed out waiting for ${providerDetails(provider).label}`);
}

/** Repair common chat-UI damage outside/inside strings: raw newlines, trailing commas, // comments, curly-quote delimiters. */
function repair(raw) {
  let out = "", inStr = false, esc = false;
  const t = raw.replace(/[\u201c\u201d]/g, '"');
  for (let i = 0; i < t.length; i++) {
    const ch = t[i];
    if (inStr) {
      if (esc) { esc = false; out += ch; continue; }
      if (ch === "\\") { esc = true; out += ch; continue; }
      if (ch === '"') { inStr = false; out += ch; continue; }
      if (ch === "\n") { out += "\\n"; continue; }
      if (ch === "\t") { out += "\\t"; continue; }
      if (ch < " ") continue;
      out += ch;
    } else {
      if (ch === '"') { inStr = true; out += ch; continue; }
      if (ch === "/" && t[i + 1] === "/") { while (i < t.length && t[i] !== "\n") i++; continue; }
      if (ch === ",") { let j = i + 1; while (/\s/.test(t[j] || "")) j++; if (t[j] === "}" || t[j] === "]") continue; }
      out += ch;
    }
  }
  return out;
}

/** Index of the bracket that closes the one at `a` (string-aware), or -1. */
function matchEnd(s, a) {
  let depth = 0, inStr = false, esc = false;
  for (let i = a; i < s.length; i++) {
    const ch = s[i];
    if (inStr) { if (esc) esc = false; else if (ch === "\\") esc = true; else if (ch === '"') inStr = false; continue; }
    if (ch === '"') inStr = true;
    else if (ch === "{" || ch === "[") depth++;
    else if (ch === "}" || ch === "]") { if (--depth === 0) return i; }
  }
  return -1;
}

/** JSON object/array found in a chat reply (ignores fences and chatter; repairs common damage). */
export function extractJSON(text, accept = null) {
  const s = text.replace(/\u00a0/g, " ");
  let lastErr = null;
  for (let a = s.search(/[\[{]/); a >= 0 && a < s.length; ) {
    const end = matchEnd(s, a);
    const cands = end > a ? [s.slice(a, end + 1)] : [];
    const close = s[a] === "{" ? "}" : "]", lb = s.lastIndexOf(close);
    if (lb > a && lb !== end) cands.push(s.slice(a, lb + 1));
    for (const c of cands) {
      for (const f of [(x) => x, repair]) {
        try { const v = JSON.parse(f(c)); if (v && typeof v === "object" && (!accept || accept(v))) return v; if (v && accept) lastErr = new Error("JSON found but it is not the expected object"); } catch (e) { lastErr = e; }
      }
    }
    const n = s.slice(a + 1).search(/[\[{]/);
    if (n < 0) break; a = a + 1 + n;
  }
  const head = s.slice(0, 300).replace(/\s+/g, " ");
  throw new Error((lastErr ? lastErr.message : "No JSON in reply") + ' | reply starts: "' + head + '"');
}

/** Code between #BEGIN and #END marker lines (cleaned of chat-UI artefacts). */
export function extractCode(text) {
  const t = text.replace(/\u00a0|\u2007|\u202f/g, " ").replace(/[\u200b-\u200f\u2028\u2029\ufeff\ue000-\uf8ff]/g, "").replace(/\r/g, "");
  const all = [...t.matchAll(/^[ \t]*#\s*BEGIN[ \t]*$/gm)];
  const m0 = all[all.length - 1];                         // last #BEGIN (earlier ones may be an echo)
  if (!m0) throw new Error("No #BEGIN/#END code block in reply");
  let code = t.slice(m0.index + m0[0].length);
  const e = code.search(/^[ \t]*#\s*END[ \t]*$/m);
  if (e >= 0) code = code.slice(0, e);
  code = code.replace(/[\u201c\u201d\u201e]/g, '"').replace(/[\u2018\u2019]/g, "'").replace(/[\u2013\u2014]/g, "-").replace(/\u2026/g, "...");
  code = code.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffd\u25af]/g, "").replace(/\t/g, "    ");
  code = code.split("\n").map((l) => { const m = l.match(/^\s*@(\d+) ?(.*)$/); return m ? "    ".repeat(+m[1]) + m[2] : l; }).join("\n");
  // Some web replies omit @N on the first function-body line. Repair only
  // unindented lines inside draw_*; keep explicit @N nesting unchanged.
  let inScene = false;
  code = code.split("\n").map((line) => {
    if (/^\s*def draw_[A-Za-z0-9_]+\s*\(/.test(line)) { inScene = true; return line.trimStart(); }
    if (inScene && /^\s*SCENES\s*=/.test(line)) { inScene = false; return line.trimStart(); }
    if (inScene && line.trim() && !/^\s/.test(line)) return `    ${line}`;
    return line;
  }).join("\n");
  return code.replace(/^\n+/, "").replace(/\s+$/, "") + "\n";
}
