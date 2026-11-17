// Bridge to the "assistant" = Claude in a claude.ai tab the user is already signed in to.
// Order of attempts: DOM injection (scripting) -> keyboard via debugger -> caller falls back to manual copy/paste.
// Everything the page returns is DATA: callers must validate it, never execute it.
const NEW = "https://claude.ai/new?incognito";   // claude.ai's own Incognito chat (not saved to history)

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---- functions that run INSIDE the claude.ai page (must be self-contained; work with English and Thai UI) ----
function pageHasEditor() { return !!document.querySelector('div[contenteditable="true"]'); }
function pagePaste(text) {
  const ed = document.querySelector('div[contenteditable="true"]');
  if (!ed) return "noeditor";
  ed.focus(); document.execCommand("selectAll"); document.execCommand("insertText", false, text);
  return "ok";
}
function pageSend() {
  const RE = /send|submit|ส่ง/i;
  const btns = [...document.querySelectorAll("button")].filter((b) => !b.disabled && RE.test(b.getAttribute("aria-label") || ""));
  const b = btns[btns.length - 1] || document.querySelector('fieldset button[type="submit"]');
  if (!b || b.disabled) return "nobutton";
  b.click(); return "ok";
}
function pageFocus() {
  const ed = document.querySelector('div[contenteditable="true"]');
  if (!ed) return false; ed.focus(); return true;
}
function pageRead() {
  const RE = /stop|หยุด/i;
  const stopBtn = [...document.querySelectorAll("button")].some((b) => RE.test(b.getAttribute("aria-label") || ""));
  const m = document.querySelectorAll('[data-is-streaming], .font-claude-response, [class*="font-claude-message"]');
  const last = m[m.length - 1];
  const flag = last && last.getAttribute("data-is-streaming") === "true";
  const pres = last ? [...last.querySelectorAll("pre")].map((x) => x.textContent).filter((x) => /#\s*BEGIN/.test(x)) : [];
  return { streaming: stopBtn || !!flag, text: last ? last.innerText : "", pres, login: /\/(login|logout)/.test(location.pathname) };
}
function pageEnsureIncognito() {
  if (/incognito/i.test(location.search + location.pathname)) return "url";
  const RE = /incognito|ไม่ระบุตัวตน|ชั่วคราว/i;
  const b = [...document.querySelectorAll("button,a")].find((x) => RE.test(x.getAttribute("aria-label") || ""));
  if (!b) return "none";
  b.click(); return "clicked";
}
function pageIsLogin() { return /\/(login|logout)/.test(location.pathname); }

async function run(tabId, func, args = []) {
  const [r] = await chrome.scripting.executeScript({ target: { tabId }, func, args });
  return r && r.result;
}

async function waitComplete(tabId, windowId, onStatus) {
  for (let i = 0; i < 60; i++) {
    const t = await chrome.tabs.get(tabId);
    if (t.status === "complete") break; await sleep(500);
  }
  // Not signed in: give the user up to 5 minutes to sign in in that tab.
  let warned = false;
  for (let i = 0; i < 600; i++) {
    if (await run(tabId, pageHasEditor)) return;
    if (!warned && i > 6) {
      warned = true;
      onStatus("Sign in to claude.ai in the opened tab (English or Thai is fine), then wait...");
      if (windowId != null) try { await chrome.windows.update(windowId, { focused: true }); } catch (e) { /* ignore */ }
    }
    await sleep(500);
  }
  throw new Error("MANUAL: claude.ai editor not found (not signed in?)");
}

export async function claudeStatus() {
  const tabs = await chrome.tabs.query({ url: "https://claude.ai/*" });
  return tabs.length ? "open" : "closed";
}

/** Open claude.ai (signed-in profile) as an Incognito chat. Reuses an existing claude.ai tab. */
async function getTab(onStatus, own = false) {
  let t;
  if (own) t = await chrome.tabs.create({ url: NEW, active: false });     // dedicated tab for parallel work
  else {
    [t] = await chrome.tabs.query({ url: "https://claude.ai/*" });
    if (!t) t = await chrome.tabs.create({ url: NEW, active: false });
    else await chrome.tabs.update(t.id, { url: NEW });
  }        // fresh chat for every request
  await sleep(800); await waitComplete(t.id, t.windowId, onStatus);
  const r = await run(t.id, pageEnsureIncognito);
  onStatus(r === "none" ? "Incognito chat button not found - continuing in a normal chat" : "Incognito chat on");
  await sleep(600);
  return t.id;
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

/** Ask Claude and return the reply text. Throws Error("MANUAL: ...") when automation can't work. */
export async function askClaude(prompt, onStatus = () => {}, own = false) {
  onStatus("Opening claude.ai (Incognito chat)...");
  const tabId = await getTab(onStatus, own);
  try { return await converse(tabId, prompt, onStatus); }
  finally { if (own) try { await chrome.tabs.remove(tabId); } catch (e) { /* already closed */ } }
}

async function converse(tabId, prompt, onStatus) {
  onStatus("Sending request...");
  let ok = (await run(tabId, pagePaste, [prompt])) === "ok";
  if (ok) { await sleep(700); ok = (await run(tabId, pageSend)) === "ok"; }
  if (!ok) { onStatus("Using keyboard fallback..."); await sendViaDebugger(tabId, prompt); }
  onStatus("Claude is writing...");
  let last = "", stable = 0, seen = false;
  for (let i = 0; i < 360; i++) {            // up to ~12 min (long scripts)
    await sleep(2000);
    const r = await run(tabId, pageRead);
    if (!r) continue;
    if (r.text) seen = true;
    if (seen && !r.streaming && r.text === last) { if (++stable >= 3) return r.text + (r.pres && r.pres.length ? "\n" + r.pres.join("\n") : ""); } else stable = 0;
    last = r.text;
    onStatus(`Claude is writing... (${last.length} chars)`);
  }
  throw new Error("MANUAL: timed out waiting for Claude");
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
  return code.replace(/^\n+/, "").replace(/\s+$/, "") + "\n";
}
