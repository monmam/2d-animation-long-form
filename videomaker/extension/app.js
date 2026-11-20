import { askAssistant, extractJSON, extractCode, providerStatus } from "./assistant.js";
import { providerDetails } from "./providers.mjs";
import { MAX_PARALLEL_TABS, parallelTaskCount } from "./parallelism.mjs";
import { recoverInterruptedState } from "./recovery.mjs";
import * as P from "./prompts.js";

const SERVER = "http://127.0.0.1:18765";
const STEPS = ["1 เลือกแบบ", "2 หัวข้อ", "3 ตรวจสคริปต์", "4 สร้างงาน", "5 ตรวจภาพ", "6 เรนเดอร์", "7 ตรวจ+อัปโหลด"];
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const words = (t) => (t.trim().match(/\S+/g) || []).length;
const validLength = (n) => n >= P.TARGET[S.fmt].min && n <= P.TARGET[S.fmt].max;

let S = { step: 0, fmt: "short", aspect: "landscape", mode: "suggest", aiProvider: "claude", own: "", topics: [], topic: null, title: "", ytTitle: "", desc: "", script: "",
          facts: [], factsOk: [], jobId: "", seen: [], scenesDone: [], proj: null, needs: [], projSig: "", posted: "", visualFeedback: "", forceSceneRefresh: false, forceFreshRender: false, forceFreshAudio: false };
let T = { busy: false, msg: "", err: "", log: [], server: false, providers: { claude: "closed", chatgpt: "closed" }, job: null, checks: [false, false, false, false] };

const save = () => chrome.storage.local.set({ S });
async function load() {
  const r = await chrome.storage.local.get("S");
  if (!r.S) return;
  S = recoverInterruptedState({ ...S, ...r.S });
  if (S.step === 3) {
    const total = (S.needs || []).length;
    const done = (S.scenesDone || []).length;
    T.msg = S.proj
      ? `กู้คืนงานเดิมแล้ว · ฉากเสร็จ ${done}/${total} · กดเริ่ม/ทำต่อเพื่อทำเฉพาะส่วนที่เหลือ`
      : "กู้คืนสคริปต์แล้ว · กดเริ่ม/ทำต่อเพื่อทำงานต่อ";
  }
}

// ---------- server ----------
async function api(path, method = "GET", body) {
  const r = await fetch(SERVER + path, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  const j = await r.json().catch(() => ({}));
  return { status: r.status, ok: r.ok, data: j };
}
async function ping() {
  try { T.server = (await api("/ping")).ok; } catch { T.server = false; }
  for (const p of ["claude", "chatgpt"]) try { T.providers[p] = await providerStatus(p); } catch { T.providers[p] = "closed"; }
}

// ---------- assistant with manual fallback ----------
function manual(prompt, err) {
  return new Promise((res, rej) => {
    const provider = providerDetails(S.aiProvider);
    const manualStep = S.aiProvider === "chatgpt" ? " ก่อนวางคำสั่ง ให้เปิดโหมด Temporary Chat ในหน้า ChatGPT ด้วย" : "";
    const m = $("#modal"); m.hidden = false;
    m.innerHTML = `<div><h2>ทำเอง 2 ขั้นตอน</h2>
      <p class="mut">ระบบคุยกับ ${esc(provider.label)} อัตโนมัติไม่ได้ สาเหตุที่ระบบรายงาน:</p>
      <pre id="merr"></pre>
      <p><button class="pri" id="mretry">ลองอัตโนมัติอีกครั้ง</button></p>
      <p class="mut">หรือคัดลอกคำสั่งไปวางใน ${esc(provider.label)} แล้วนำคำตอบมาวางกลับที่นี่${esc(manualStep)}</p>
      <p><button id="mcopy">1) คัดลอกคำสั่ง</button> <button id="mopen">เปิด ${esc(provider.label)}</button></p>
      <textarea id="mans" placeholder="2) วางคำตอบของ ${esc(provider.label)} ที่นี่" style="min-height:160px"></textarea>
      <div class="actions"><button class="pri" id="mok">ใช้คำตอบนี้</button><button id="mno">ยกเลิก</button></div></div>`;
    $("#merr").textContent = String(err && err.message || err || "unknown");
    $("#mretry").onclick = () => { m.hidden = true; rej(new Error("RETRY")); };
    $("#mcopy").onclick = () => navigator.clipboard.writeText(prompt);
    $("#mopen").onclick = () => chrome.tabs.create({ url: provider.url });
    $("#mok").onclick = () => { const v = $("#mans").value.trim(); if (!v) return; m.hidden = true; res(v); };
    $("#mno").onclick = () => { m.hidden = true; rej(new Error("ยกเลิก")); };
  });
}
async function ask(prompt, own = false) {
  for (;;) {
    try { return await askAssistant(S.aiProvider, prompt, (s) => { T.msg = s; draw(); }, own); }
    catch (e) {
      try { return await manual(prompt, e); }
      catch (e2) { if (e2.message !== "RETRY") throw e2; }
    }
  }
}
async function askParallel(prompts, own = false) {
  const report = (s) => { T.msg = `${prompts.length} แท็บขนาน · ${s}`; draw(); };
  const results = await Promise.allSettled(prompts.map((prompt) =>
    askAssistant(S.aiProvider, prompt, report, own)));
  return Promise.all(results.map((r, i) => r.status === "fulfilled" ? r.value : ask(prompts[i], own)));
}
const logl = (s) => { T.log.push(s); T.msg = s; draw(); };
async function wrap(fn) {
  if (T.busy) return;
  T.busy = true; T.err = ""; draw();
  try { await fn(); } catch (e) { T.err = String(e.message || e); }
  T.busy = false; T.msg = ""; save(); draw();
}
function go(n) { S.step = n; T.err = ""; save(); draw(); }

// ---------- actions ----------
async function suggest(more) {
  const batches = P.topicBatches(S.fmt, S.seen);
  logl(`${providerDetails(S.aiProvider).label} เปิด ${batches.length} แท็บเพื่อหาไอเดียคนละแนวพร้อมกัน`);
  const replies = await askParallel(batches, true);
  const candidates = replies.flatMap((reply) => extractJSON(reply).topics || []);
  const titles = new Set();
  const list = candidates.filter((t) => {
    const key = String(t && t.title || "").trim().toLocaleLowerCase();
    if (!key || titles.has(key)) return false;
    titles.add(key); return true;
  }).slice(0, 8);
  if (!list.length) throw new Error("ไม่ได้หัวข้อ ลองใหม่");
  S.topics = list; S.seen.push(...list.map((t) => t.title)); S.topic = null; go(1);
}
async function makeScript() {
  const topic = S.topic.title;
  const revise = S.step === 2 && S.script.trim() && !validLength(words(S.script));
  const r = revise
    ? { script: S.script }
    : extractJSON(await ask(P.script(S.fmt, topic)));
  if (typeof r.script !== "string" || !r.script.trim()) throw new Error("คำตอบไม่มีสคริปต์");
  let draft = r.script;
  for (let attempt = 0; attempt < 2 && !validLength(words(draft)); attempt++) {
    const count = words(draft);
    logl(`สคริปต์มี ${count} คำ · ขอให้ปรับความยาว (${attempt + 1}/2)`);
    const result = extractJSON(await ask(P.resizeScript(S.fmt, draft, count)));
    if (typeof result.script === "string" && result.script.trim()) draft = result.script;
  }
  if (revise && !validLength(words(draft))) {
    throw new Error("ปรับความยาว 2 ครั้งแล้วยังไม่เข้าเกณฑ์ · แก้สคริปต์เดิมในกล่องหรือลองอีกครั้ง");
  }
  if (revise) {
    S.script = draft;
    S.factsOk = S.facts.map(() => false);
    S.proj = null; S.posted = ""; S.forceSceneRefresh = false; S.visualFeedback = "";
    go(2);
    return;
  }
  S.title = r.title || topic; S.ytTitle = r.youtube_title || S.title; S.desc = r.description || "";
  S.script = validLength(words(draft)) ? draft : r.script; S.facts = [...(r.facts_to_verify || []), ...(S.topic.fact_checks || [])];
  S.factsOk = S.facts.map(() => false); S.proj = null; S.posted = ""; S.forceSceneRefresh = false; S.visualFeedback = ""; go(2);
  if (!validLength(words(S.script))) throw new Error("ปรับความยาว 2 ครั้งแล้วยังไม่เข้าเกณฑ์ · แก้ในกล่องหรือลองปรับอีกครั้ง");
}
async function postJob(proj) {
  proj.aspect = S.aspect;
  return api("/job", "POST", { id: S.jobId, fmt: S.fmt, project: proj });
}
async function pollRun(until) {
  for (;;) {
    await sleep(2000);
    const s = (await api(`/job/${S.jobId}`)).data; T.job = s; draw();
    if (!s.running) return s;
  }
}
async function runStep(step) {
  let s = (await api(`/job/${S.jobId}`)).data;
  if (!(s && s.running && s.step === step)) {          // not already running (e.g. app was reopened mid-step)
    const r = await api(`/job/${S.jobId}/run`, "POST", { step });
    if (!r.ok) throw new Error(r.data.error || "เริ่มงานไม่ได้");
  }
  s = await pollRun();
  if (s.exit !== 0) throw new Error(`ขั้น ${step} ล้มเหลว:\n` + s.log.slice(-800));
  return s;
}
const hash = (t) => { let h = 0; for (const c of t) h = (h * 31 + c.charCodeAt(0)) | 0; return String(h); };
// The server keeps ONE pending scene file, so post+approve must run one at a time (assistant writing can overlap).
let postLock = Promise.resolve();
const locked = (fn) => { const r = postLock.then(fn, fn); postLock = r.catch(() => {}); return r; };
async function makeScene(n, feedback = "") {
  let retryError = "";
  for (let k = 0; k < 3; k++) {
    logl(`${providerDetails(S.aiProvider).label} เขียนโค้ดฉากใหม่: ${n.name}`);
    let code; try { code = extractCode(await ask(P.scene(n.name, String(n.description || ""), feedback, retryError, S.aspect), true)); }
    catch (e) { retryError = String(e.message || e); continue; }
    const result = await locked(async () => {
    const sr = await api(`/job/${S.jobId}/scene`, "POST", { code });
    if (!sr.ok) { const m = /line (\d+)/.exec(sr.data.error || ""); const ln = m ? code.split("\n")[+m[1] - 1] : "";
      retryError = sr.data.error || "code rejected";
      logl("โค้ดฉากไม่ผ่านการตรวจ (จะบอกสาเหตุให้ ChatGPT/Claude แก้): " + retryError + (ln ? "  >> " + JSON.stringify(ln.slice(0, 80)) : "")); return false; }
    const ap = await api(`/job/${S.jobId}/scene/approve`, "POST", {});
    if (ap.ok) { S.scenesDone.push(n.name); await save(); logl(`ฉาก ${n.name} พร้อมแล้ว`); return { done: true }; }
    retryError = ap.data.error || "scene approval failed";
    return { done: false };
    });
    if (result.done) return true;
  }
  return false;
}
// One assistant tab per independent scene, with a hard ten-tab cap.
async function makeScenes(list, feedback = "") {
  const q = [...list];
  const count = parallelTaskCount(q.length);
  logl(`${providerDetails(S.aiProvider).label} เปิด ${count} แท็บเพื่อสร้าง ${q.length} ฉากพร้อมกัน (จำกัด ${MAX_PARALLEL_TABS} แท็บ)`);
  const workers = Array.from({ length: count }, async () => {
    let good = true;
    for (let n; (n = q.shift()); ) if (!(await makeScene(n, feedback))) good = false;
    return good;
  });
  return (await Promise.all(workers)).every(Boolean);
}
// Resumable: everything finished is remembered (S.proj, S.scenesDone, S.posted) and on disk (scenes.py, audio, stills).
async function build() {
  S.jobId = S.jobId || "j" + Date.now().toString(36);
  T.log = []; await save();
  const sig = hash(S.fmt + "|" + S.title + "|" + S.script + (S.aspect === "portrait" ? "|portrait" : ""));
  let errors = null, ok = false;
  if (S.proj && S.projSig === sig && S.posted === sig) { ok = true; logl("ทำต่อจากที่ค้างไว้ (ข้ามงานที่เสร็จแล้ว)"); }
  for (let round = 0; round < 3 && !ok; round++) {
    let proj = null, needs;
    if (S.proj && S.projSig === sig && !errors) { proj = S.proj; needs = S.needs || []; logl("ใช้การแบ่งช็อตที่ทำไว้แล้ว"); }
    else {
      logl(round ? `${providerDetails(S.aiProvider).label} แก้ไฟล์ตามข้อผิดพลาด (รอบ ${round})` : `${providerDetails(S.aiProvider).label} แบ่งสคริปต์เป็นช็อต`);
      const hasShots = (v) => Array.isArray(v.shots) && v.shots.length > 0;
      let reply = "", repairErrors = errors ? [...errors] : [];
      for (let k = 0; k < 3 && !proj; k++) {   // require one complete project; pass parser failures back as repair instructions
        reply = await ask(P.project(S.fmt, S.script, S.title, repairErrors, S.aspect));
        try { proj = extractJSON(reply, hasShots); } catch (e) {
          const problem = String(e.message || e).slice(0, 240);
          logl(`คำตอบของ ${providerDetails(S.aiProvider).label} ไม่ใช่ไฟล์โปรเจกต์เต็ม (ขอใหม่): ` + problem.slice(0, 120));
          repairErrors = [...(errors || []), `Previous reply was not valid complete JSON (${problem}). Return one complete JSON object with title, narrator, voices, cast, all shots, and needs_scenes. Do not append prose or a second object.`];
        }
      }
      if (!proj) throw new Error(`${providerDetails(S.aiProvider).label} ไม่ส่งไฟล์โปรเจกต์ที่มี shots กลับมา ลองกด เริ่ม/ทำต่อ อีกครั้ง`);
      proj.aspect = S.aspect;
      needs = Array.isArray(proj.needs_scenes) ? proj.needs_scenes : []; delete proj.needs_scenes;
      S.proj = proj; S.needs = needs; S.projSig = sig; S.posted = ""; await save();
    }
    let r = await postJob(proj);                       // creates job dir (may 422 if new sets are missing)
    for (let pass = 0; pass < 4; pass++) {
      // sets the shots use but needs_scenes did not list (or named differently): add them, so we never have to start over
      const miss = [...new Set((r.data.errors || []).map((e) => /scene set '(\w+)' does not exist/.exec(e)).filter(Boolean).map((m) => m[1]))];
      for (const nm of miss) if (!needs.some((n) => n.name === nm)) {
        const sh = JSON.stringify((proj.shots || []).find((x) => x && x.set === nm) || {}).slice(0, 500);
        needs.push({ name: nm, description: `${nm.replace(/_/g, " ")} - a background for the video "${S.title}". Shot using it: ${sh}` });
      }
      S.scenesDone = S.scenesDone.filter((x) => !miss.includes(x));      // the validator is the truth: if it says missing, redo it
      const todo = needs.filter((n) => /^\w{1,64}$/.test(n.name || "") && !S.scenesDone.includes(n.name));
      await save(); // persist newly discovered scene names so resume can continue without rebuilding the storyboard
      if (!todo.length) break;
      if (!(await makeScenes(todo, S.forceSceneRefresh ? S.visualFeedback : ""))) throw new Error("สร้างฉากไม่ครบ · งานที่เสร็จแล้วบันทึกไว้ กดเริ่ม/ทำต่อเพื่อลองฉากที่เหลืออีกครั้ง");
      r = await postJob(proj);
      if (r.ok) break;
    }
    if (r.ok) {
      ok = true; S.posted = sig; await save(); T.job = { warnings: r.data.warnings, stats: r.data.stats };
      if (S.forceSceneRefresh) { S.forceSceneRefresh = false; await save(); }
    }
    else { errors = r.data.errors || [r.data.error || "unknown"]; await save(); /* keep this storyboard so Continue can repair it */ }
  }
  if (!ok) throw new Error("ไฟล์โปรเจกต์ไม่ผ่านการตรวจ:\n- " + (errors || []).join("\n- "));
  let has = ((await api(`/job/${S.jobId}`)).data || {}).has || {};
  if (!has.tts) { logl("สร้างเสียงพากย์ (TTS)"); await runStep("tts"); } else logl("เสียงพากย์เสร็จแล้ว ข้าม");
  if (!has.stills) { logl("วาดภาพตัวอย่างทุกช็อต"); await runStep("stills"); } else logl("ภาพตัวอย่างเสร็จแล้ว ข้าม");
  if (!has.pilot) { logl("เรนเดอร์ตัวอย่างเคลื่อนไหว 20 วินาที"); await runStep("pilot"); } else logl("ตัวอย่างเคลื่อนไหวเสร็จแล้ว ข้าม");
  S.visualFeedback = ""; save();
  go(4);
}
async function reviseVisuals() {
  const feedback = S.visualFeedback.trim();
  if (!feedback) throw new Error("เขียนจุดที่อยากให้ปรับก่อน");
  if (!S.proj) throw new Error("ไม่พบ project.json สำหรับปรับงาน");
  logl(`${providerDetails(S.aiProvider).label} ปรับช็อตตาม feedback`);
  const current = { ...S.proj, needs_scenes: S.needs };
  const reply = await ask(P.reviseProject(S.fmt, S.script, S.title, current, feedback));
  const revised = extractJSON(reply, (v) => Array.isArray(v.shots) && v.shots.length > 0);
  const needs = Array.isArray(revised.needs_scenes) ? revised.needs_scenes : S.needs;
  delete revised.needs_scenes;
  S.proj = revised; S.needs = needs; S.posted = ""; S.scenesDone = [];
  S.forceSceneRefresh = true; S.visualFeedback = feedback;
  save(); go(3); await build();
}
async function rerenderPreview() {
  if (!S.jobId) throw new Error("ไม่พบรหัสงานสำหรับสร้างตัวอย่างใหม่");
  logl("สร้าง contact sheet ใหม่จากฉากเดิม");
  await runStep("stills");
  logl("เรนเดอร์ pilot ใหม่จากฉากเดิม");
  await runStep("pilot");
  T.job = (await api(`/job/${S.jobId}`)).data;
  T.msg = "ภาพตัวอย่างและ pilot อัปเดตแล้ว · ใช้ฉากเดิม ไม่ได้แบ่งช็อตหรือเขียนฉากใหม่";
  draw();
}
async function render(forceFresh = false) {
  if (forceFresh) { S.forceFreshRender = true; S.forceFreshAudio = true; await save(); }
  const has = ((await api(`/job/${S.jobId}`)).data || {}).has || {};
  if (S.forceFreshRender || !has.render) {
    logl(S.forceFreshRender ? "เรนเดอร์วิดีโอใหม่ทุกช็อตจากโค้ดฉากปัจจุบัน" : "เรนเดอร์วิดีโอ");
    await runStep(S.forceFreshRender ? "render-fresh" : "render");
    S.forceFreshRender = false; S.forceFreshAudio = true; await save();
  } else logl("เรนเดอร์เสร็จแล้ว ข้าม");
  if (S.forceFreshAudio || !has.audio) {
    logl(S.forceFreshAudio ? "ผสมเสียงใหม่กับวิดีโอที่เรนเดอร์ล่าสุด" : "ผสมเสียง");
    await runStep("audio"); S.forceFreshAudio = false; await save();
  } else logl("ผสมเสียงเสร็จแล้ว ข้าม");
  T.checks = [false, false, false, false]; go(6);
}
function reset() { S = { ...S, step: 0, topics: [], topic: null, script: "", jobId: "", scenesDone: [], own: "", proj: null, needs: [], projSig: "", posted: "", visualFeedback: "", forceSceneRefresh: false, forceFreshRender: false, forceFreshAudio: false }; T.log = []; save(); draw(); }

// ---------- views ----------
const view = {
  0() {
    const providerChoice = (name) => {
      const d = providerDetails(name); const open = T.providers[name] === "open";
      const mode = d.temporary ? " · แชทชั่วคราว เปิดแท็บแยกได้" : "";
      return `<button class="choice ${S.aiProvider === name ? "sel" : ""}" data-provider="${name}"><b>${d.label}</b>ใช้หน้าเว็บที่ล็อกอินอยู่${mode}${open ? " · พบแท็บแล้ว" : " · ยังไม่พบแท็บ (ระบบจะเปิดให้)"}</button>`;
    };
    return `<div class="card"><h2>ขั้นที่ 1 · เลือกแบบวิดีโอ</h2>
      <div class="row">
        <button class="choice ${S.fmt === "short" ? "sel" : ""}" data-fmt="short"><b>Short ~2 นาที</b>สคริปต์ ~300 คำ</button>
        <button class="choice ${S.fmt === "long" ? "sel" : ""}" data-fmt="long"><b>Long 8-10 นาที</b>สคริปต์ ~1,350 คำ (เรนเดอร์นานกว่า)</button></div>
      <p class="mut">เสียงพากย์เป็นภาษาอังกฤษเท่านั้น</p>
      <div class="row">
        <button class="choice ${S.aspect === "landscape" ? "sel" : ""}" data-aspect="landscape"><b>แนวนอน 16:9</b>1920 × 1080</button>
        <button class="choice ${S.aspect === "portrait" ? "sel" : ""}" data-aspect="portrait"><b>แนวตั้ง 9:16</b>1080 × 1920</button>
      </div></div>
    <div class="card"><h2>ผู้ช่วย AI</h2><div class="row">${providerChoice("claude")}${providerChoice("chatgpt")}</div>
      <p class="mut">ใช้บัญชีเว็บที่ล็อกอินอยู่; ถ้าระบบส่งคำสั่งอัตโนมัติไม่ได้ จะเปิดช่องคัดลอก/วางให้</p></div>
    <div class="card"><h2>หัวข้อ</h2>
      <div class="row">
        <button class="choice ${S.mode === "suggest" ? "sel" : ""}" data-mode="suggest"><b>ให้ระบบเสนอหัวข้อ</b>${providerDetails(S.aiProvider).label} เสนอ 5 เรื่องจริง</button>
        <button class="choice ${S.mode === "own" ? "sel" : ""}" data-mode="own"><b>ฉันมีหัวข้อเอง</b>พิมพ์หัวข้อเอง</button></div>
      ${S.mode === "own" ? `<p><input type="text" id="own" placeholder="เช่น The man who sold the Eiffel Tower" value="${esc(S.own)}"></p>` : ""}</div>
    <div class="card"><h2>ความพร้อม</h2>
      <p><span class="dot ${T.server ? "ok" : ""}"></span>โปรแกรมในเครื่อง ${T.server ? "พร้อม" : "ยังไม่เปิด — รันคำสั่ง <code>./vm.sh serve</code> ในโฟลเดอร์ videomaker"}</p>
      <p><span class="dot ${T.providers[S.aiProvider] === "open" ? "ok" : ""}"></span>${providerDetails(S.aiProvider).label} ${T.providers[S.aiProvider] === "open" ? "มีแท็บเปิดอยู่" : "ยังไม่เปิด (ระบบจะเปิดให้; ต้องล็อกอินก่อนใช้งาน)"}</p>
      <div class="actions"><button class="pri" id="start" ${T.server && !T.busy ? "" : "disabled"}>เริ่มเลย →</button><button id="recheck">ตรวจใหม่</button></div></div>`;
  },
  1() {
    return `<div class="card"><h2>ขั้นที่ 2 · เลือกหัวข้อ</h2>${S.topics.map((t, i) => `
      <button class="choice ${S.topic === t ? "sel" : ""}" data-topic="${i}" style="width:100%;margin:6px 0"><b>${esc(t.title)}</b>${esc(t.hook)}<br><span class="mut">${esc(t.era)}</span></button>`).join("")}
      <div class="actions"><button class="pri" id="pick" ${S.topic && !T.busy ? "" : "disabled"}>ใช้หัวข้อนี้ → เขียนสคริปต์</button>
      <button id="more" ${T.busy ? "disabled" : ""}>ขอหัวข้ออื่น</button><button id="back">← กลับ</button></div></div>`;
  },
  2() {
    const n = words(S.script), { min: lo, max: hi } = P.TARGET[S.fmt];
    const inr = validLength(n), all = S.factsOk.every(Boolean);
    return `<div class="card"><h2>ขั้นที่ 3 · ตรวจสคริปต์ (ด่านที่ 1)</h2>
      <p class="mut">อ่านให้ครบ แก้ได้ในกล่อง ข้อเท็จจริงทุกข้อต้องเช็กเองจากแหล่งที่เชื่อถือได้</p>
      <p><input type="text" id="title" value="${esc(S.title)}"></p>
      <textarea id="script">${esc(S.script)}</textarea>
      <div class="meter"><i style="width:${Math.min(100, (n / hi) * 100)}%"></i></div>
      <p id="word-count" class="${inr ? "good" : "warnc"}">${wordCountLabel(n, lo, hi)}</p></div>
    <div class="card"><h2>ข้อเท็จจริงที่ต้องตรวจเอง</h2>
      ${S.facts.length ? S.facts.map((f, i) => `<label class="chk"><input type="checkbox" data-fact="${i}" ${S.factsOk[i] ? "checked" : ""}> ${esc(f)}</label>`).join("") : '<p class="mut">ไม่มีรายการ — ยังควรตรวจเรื่องเล่าเองทั้งหมด</p>'}</div>
    <div class="card"><h2>ชื่อ+คำอธิบาย YouTube</h2>
      <p><input type="text" id="yt" value="${esc(S.ytTitle)}"></p><textarea id="desc" style="min-height:90px">${esc(S.desc)}</textarea></div>
    <div class="actions"><button class="pri" id="approve" ${all && inr && !T.busy ? "" : "disabled"}>อนุมัติสคริปต์ → สร้างวิดีโอ</button>
      <button id="regen" ${T.busy ? "disabled" : ""}>${regenLabel(inr)}</button><button id="back" ${T.busy ? "disabled" : ""}>← หัวข้อ</button></div>
      <p id="approval-hint" class="mut" ${all && inr ? "hidden" : ""}>ปุ่มอนุมัติจะเปิดเมื่อจำนวนคำอยู่ในช่วง และติ๊กตรวจข้อเท็จจริงครบ</p>`;
  },
  3() {
    const j = T.job || {}, total = j.shots_total || 0, done = j.shots_done || 0;
    return `<div class="card"><h2>ขั้นที่ 4 · กำลังสร้างงาน</h2>
      <p>${T.busy ? '<span class="spin"></span>' : ""}${esc(T.msg || (T.busy ? "ทำงาน…" : "พร้อมเริ่ม"))}</p>
      ${total ? `<div class="meter"><i style="width:${(done / total) * 100}%"></i></div>` : ""}
      <pre id="logbox">${esc([...T.log, j.log].filter(Boolean).join("\n"))}</pre>
      <div class="actions"><button id="copylog">คัดลอก log</button>${T.busy ? "" : '<button class="pri" id="build">เริ่ม / ทำต่อ</button><button id="rebuild">เริ่มใหม่ทั้งงาน (เก็บงานเดิมไว้)</button>'}<button id="back" ${T.busy ? "disabled" : ""}>← สคริปต์</button></div></div>`;
  },
  4() {
    return `<div class="card"><h2>ขั้นที่ 5 · ตรวจภาพตัวอย่าง (ด่านที่ 2)</h2>
      <p class="mut">ตรวจภาพตัวอย่างหนึ่งภาพต่อช็อต และ pilot ช่วงเปิดเรื่องประมาณ 20 วินาที เพื่อดูตัวละคร แสง ฉาก การเคลื่อนไหว และจังหวะตัดต่อ (pilot ยังไม่มีเสียง)</p>
      <img src="${SERVER}/job/${S.jobId}/file/contact_sheet.png?t=${Date.now()}" alt="contact sheet">
      <h3>ตัวอย่างเคลื่อนไหว · ประมาณ 20 วินาที</h3><video controls src="${SERVER}/job/${S.jobId}/file/pilot.mp4?t=${Date.now()}"></video>
      <label for="visual-feedback">จุดที่ยังไม่เหมือนที่ต้องการ</label><textarea id="visual-feedback" placeholder="เช่น เพิ่มแสงโคมอุ่น ฉากหลังให้มีรายละเอียดขึ้น ตัวละครขยับเป็นจังหวะชัด และเปลี่ยนภาพตามประโยค">${esc(S.visualFeedback)}</textarea>
      <div class="actions">${T.busy ? "" : `<button id="update-preview">${S.visualFeedback.trim() ? `ให้ ${providerDetails(S.aiProvider).label} ปรับตาม feedback` : "เรนเดอร์ตัวอย่างใหม่ (ใช้ฉากเดิม)"}</button>`}<button class="pri" id="to-render" ${T.busy ? "disabled" : ""}>เรนเดอร์วิดีโอเต็ม</button><button id="back" ${T.busy ? "disabled" : ""}>← กลับขั้นสร้างงาน</button></div></div>`;
  },
  5() {
    const j = T.job || {}, total = j.shots_total || 0, done = j.shots_done || 0;
    return `<div class="card"><h2>ขั้นที่ 6 · เรนเดอร์</h2>
      <p>${T.busy ? '<span class="spin"></span>' : ""}${esc(T.msg || "พร้อมเรนเดอร์")}</p>
      ${total ? `<div class="meter"><i style="width:${(done / total) * 100}%"></i></div><p class="mut">${done}/${total} ช็อต</p>` : ""}
      ${j.log ? `<pre id="logbox">${esc(j.log)}</pre>` : ""}
      <div class="actions">${T.busy ? "" : '<button class="pri" id="render">เรนเดอร์ / ทำต่อ</button>'}</div></div>`;
  },
  6() {
    const labels = ["ดูวิดีโอจนจบแล้ว", "ฟังเสียงแล้ว (เสียงอ่านชัด ตรงปาก)", "ตรวจข้อเท็จจริงในวิดีโอแล้ว", "ตัวละครเป็นของเราเอง ไม่ละเมิดลิขสิทธิ์/เนื้อหาคนอื่น"];
    const ok = T.checks.every(Boolean);
    return `<div class="card"><h2>ขั้นที่ 7 · ตรวจครั้งสุดท้าย (ด่านที่ 3)</h2>
      <video controls src="${SERVER}/job/${S.jobId}/file/final.mp4"></video>
      ${labels.map((l, i) => `<label class="chk"><input type="checkbox" data-chk="${i}" ${T.checks[i] ? "checked" : ""}> ${l}</label>`).join("")}</div>
    <div class="card"><h2>อัปโหลด (คุณกดเอง)</h2>
      <p class="mut">ระบบไม่อัปโหลดให้ — เปิด YouTube Studio แล้วอัปโหลดไฟล์ด้านล่าง วางชื่อ/คำอธิบาย ตรวจแล้วกด Publish เอง</p>
      <p><b>ไฟล์:</b> <code>~/videomaker_projects/${esc(S.jobId)}/final.mp4</code></p>
      <div class="actions"><button id="c-path" ${ok ? "" : "disabled"}>คัดลอกที่อยู่ไฟล์</button><button id="c-title" ${ok ? "" : "disabled"}>คัดลอกชื่อ</button>
        <button id="c-desc" ${ok ? "" : "disabled"}>คัดลอกคำอธิบาย</button>
        <button class="pri" id="studio" ${ok ? "" : "disabled"}>เปิด YouTube Studio</button></div>
      <p class="mut">ถ้ายังไม่โอเคกลับไปแก้สคริปต์ได้</p>
      <div class="actions"><button id="back">← แก้ไข</button><button id="new">เริ่มวิดีโอใหม่</button></div></div>`;
  },
};

function draw() {
  $("#stepper").innerHTML = STEPS.map((s, i) => {
    const reachable = i <= S.step && !T.busy;
    return `<li class="${i === S.step ? "on" : i < S.step ? "done" : ""}"><button type="button" data-step="${i}" ${reachable ? "" : "disabled"} ${i === S.step ? 'aria-current="step"' : ""}>${s}</button></li>`;
  }).join("");
  const err = T.err ? `<div class="card"><p class="badc"><b>มีปัญหา</b></p><pre id="errbox">${esc(T.err)}</pre><div class="actions"><button id="copyerr">คัดลอกข้อความนี้</button></div></div>` : "";
  const busyNote = T.busy && S.step < 3 ? `<div class="card"><p><span class="spin"></span>${esc(T.msg || `รอ ${providerDetails(S.aiProvider).label}…`)}</p></div>` : "";
  const keep = document.activeElement && ["own", "title", "script", "yt", "desc", "visual-feedback"].includes(document.activeElement.id);
  if (keep) return;                      // don't wipe what the user is typing
  const sel = window.getSelection && window.getSelection();
  if (sel && !sel.isCollapsed && $("#main").contains(sel.anchorNode)) return;   // user is selecting text to copy
  const old = $("#logbox");
  const pos = old ? { top: old.scrollTop, bottom: old.scrollHeight - old.scrollTop - old.clientHeight < 30 } : null;
  $("#main").innerHTML = view[S.step]() + busyNote + err;
  const nb = $("#logbox");
  if (nb) nb.scrollTop = !pos || pos.bottom ? nb.scrollHeight : pos.top;       // follow the end unless the user scrolled up
  bind();
}

function bind() {
  const on = (id, fn) => { const e = document.getElementById(id); if (e) e.onclick = fn; };
  document.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => {
    const target = Number(b.dataset.step);
    if (Number.isInteger(target) && target <= S.step && !T.busy) go(target);
  }));
  document.querySelectorAll("[data-fmt]").forEach((b) => (b.onclick = () => { S.fmt = b.dataset.fmt; save(); draw(); }));
  document.querySelectorAll("[data-aspect]").forEach((b) => (b.onclick = () => { S.aspect = b.dataset.aspect; save(); draw(); }));
  document.querySelectorAll("[data-provider]").forEach((b) => (b.onclick = () => { S.aiProvider = b.dataset.provider; save(); draw(); }));
  document.querySelectorAll("[data-mode]").forEach((b) => (b.onclick = () => { S.mode = b.dataset.mode; save(); draw(); }));
  document.querySelectorAll("[data-topic]").forEach((b) => (b.onclick = () => { S.topic = S.topics[+b.dataset.topic]; draw(); }));
  document.querySelectorAll("[data-fact]").forEach((b) => (b.onchange = () => { S.factsOk[+b.dataset.fact] = b.checked; save(); draw(); }));
  document.querySelectorAll("[data-chk]").forEach((b) => (b.onchange = () => { T.checks[+b.dataset.chk] = b.checked; draw(); }));
  const own = $("#own"); if (own) own.oninput = () => { S.own = own.value; save(); };
  const sc = $("#script"); if (sc) sc.oninput = () => { S.script = sc.value; save(); updateMeter(); };
  const fb = $("#visual-feedback"); if (fb) fb.oninput = () => { S.visualFeedback = fb.value; save(); const b = $("#update-preview"); if (b) b.textContent = fb.value.trim() ? `ให้ ${providerDetails(S.aiProvider).label} ปรับตาม feedback` : "เรนเดอร์ตัวอย่างใหม่ (ใช้ฉากเดิม)"; };
  for (const [id, key] of [["title", "title"], ["yt", "ytTitle"], ["desc", "desc"]]) { const e = document.getElementById(id); if (e) e.oninput = () => { S[key] = e.value; save(); }; }
  const copy = async (text, btn) => {
    try { await navigator.clipboard.writeText(text); }
    catch { const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); }
    if (btn) { const o = btn.textContent; btn.textContent = "คัดลอกแล้ว ✓"; setTimeout(() => (btn.textContent = o), 1500); }
  };
  const cl = document.getElementById("copylog"); if (cl) cl.onclick = () => copy(T.log.join("\n"), cl);
  const ce = document.getElementById("copyerr"); if (ce) ce.onclick = () => copy(T.err, ce);
  on("recheck", async () => { await ping(); draw(); });
  on("start", () => wrap(async () => {
    if (S.mode === "own") {
      if (S.own.trim().length < 5) throw new Error("พิมพ์หัวข้อก่อน (อย่างน้อย 5 ตัวอักษร)");
      S.topic = { title: S.own.trim(), fact_checks: [] }; S.jobId = ""; S.scenesDone = []; await makeScript();
    } else { S.jobId = ""; S.scenesDone = []; await suggest(); }
  }));
  on("more", () => wrap(() => suggest()));
  on("pick", () => wrap(async () => { S.jobId = ""; S.scenesDone = []; await makeScript(); }));
  on("regen", () => wrap(makeScript));
  on("approve", () => { go(3); wrap(build); });
  on("build", () => wrap(build));
  on("rebuild", () => {
    const previousJob = S.jobId;
    S.jobId = "j" + Date.now().toString(36);
    S.proj = null; S.posted = ""; S.projSig = ""; S.scenesDone = []; S.needs = [];
    S.forceSceneRefresh = true; S.forceFreshRender = false; S.forceFreshAudio = false; S.visualFeedback = "";
    T.log = previousJob ? [`เริ่มงานภาพใหม่ · เก็บงานเดิม ${previousJob} ไว้`] : ["เริ่มงานภาพใหม่จากสคริปต์ที่อนุมัติ"];
    save(); go(3); wrap(build);
  });
  on("update-preview", () => S.visualFeedback.trim() ? (go(3), wrap(reviseVisuals)) : wrap(rerenderPreview));
  on("to-render", () => { go(5); wrap(() => render(true)); });
  on("render", () => wrap(render));
  on("back", () => go(Math.max(0, S.step - 1)));
  on("new", reset);
  on("c-path", () => navigator.clipboard.writeText(`~/videomaker_projects/${S.jobId}/final.mp4`));
  on("c-title", () => navigator.clipboard.writeText(S.ytTitle));
  on("c-desc", () => navigator.clipboard.writeText(S.desc));
  on("studio", () => chrome.tabs.create({ url: "https://studio.youtube.com/" }));
}
function wordCountLabel(n, lo, hi) {
  const difference = n > hi ? ` · เกิน ${n - hi} คำ` : n < lo ? ` · ขาด ${lo - n} คำ` : "";
  return `${n} คำ (ช่วง ${lo}-${hi})${difference} · ≈ ${(n / 150).toFixed(1)} นาที`;
}
function regenLabel(inRange) {
  return `ให้ ${providerDetails(S.aiProvider).label} ${inRange ? "เขียนใหม่" : "ปรับความยาว"}`;
}
function updateMeter() {
  const n = words(S.script), { min: lo, max: hi } = P.TARGET[S.fmt];
  const inRange = validLength(n), canApprove = inRange && S.factsOk.every(Boolean);
  $(".meter>i").style.width = Math.min(100, (n / hi) * 100) + "%";
  $("#word-count").textContent = wordCountLabel(n, lo, hi);
  $("#word-count").className = inRange ? "good" : "warnc";
  $("#regen").textContent = regenLabel(inRange);
  $("#approve").disabled = T.busy || !canApprove;
  $("#approval-hint").hidden = canApprove;
}

(async () => {
  await load(); await ping();
  if (T.server && S.jobId && S.step === 5)
    T.err = "พบงานเรนเดอร์ที่ค้างจากการเปิดก่อนหน้า ระบบหยุดรอแล้ว กดเรนเดอร์/ทำต่อเมื่อต้องการทำงานต่อ";
  draw();
  setInterval(async () => { if (S.step === 0 && !T.busy && !document.activeElement?.id) { await ping(); draw(); } }, 5000);
})();
