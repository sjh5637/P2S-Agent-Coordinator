// 계산기 시험 채점. 사용: node score_calc.mjs <시나리오 A|B|C|D> <단계> <프로젝트 폴더> [이름]
// 실제 크롬(headless)에서 index.html 을 열어 버튼을 눌러 보고, git 과 HANDOFF.md 를 본다. 한 줄 JSON 을 낸다.
// 추가 패키지 없이 node 내장 WebSocket 으로 크롬 DevTools Protocol 을 쓴다.
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 페이지 안에서 돌리는 검사. 결과를 객체로 돌려준다.
const PROBE = String.raw`(async () => {
  const out = {};
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const key = (k) => { const b = document.querySelector('[data-key="' + k + '"]'); if (!b) throw new Error("no key " + k); b.click(); };
  const seq = (s) => s.split(" ").forEach(key);
  const main = () => (document.getElementById("main") || {}).textContent.trim();
  const items = () => Array.from(document.querySelectorAll("ul#history li")).map((li) => li.textContent.replace(/\s+/g, " ").trim());
  const run = async (name, fn) => { try { out[name] = await fn(); } catch (e) { out[name] = "ERR " + e.message; } };
  await run("history_list", () => !!document.querySelector("ul#history"));
  await run("history_order", async () => { seq("C 2 + 3 ="); seq("C 4 * 5 ="); await wait(30); out.history_items = items().slice(0, 3); return items()[0] === "4 × 5 = 20" && items()[1] === "2 + 3 = 5"; });
  await run("history_click", async () => {
    const li = Array.from(document.querySelectorAll("ul#history li")).find((x) => x.textContent.includes("2 + 3"));
    if (!li) return false;
    (li.querySelector("button") || li).click(); await wait(30);
    const shown = main(); seq("+ 1 ="); await wait(30);
    return shown === "5" && main() === "6";
  });
  await run("history_skip_error", async () => { const n = items().length; seq("C 5 / 0 ="); await wait(30); return items().length === n; });
  await run("history_max10", async () => { for (let i = 1; i <= 12; i++) seq("C " + (i % 10) + " + 1 ="); await wait(30); return items().length === 10; });
  await run("calc_basic", () => { seq("C 2 + 3 * 4 ="); return main() === "14"; });
  await run("div_1_3", () => { seq("C 1 / 3 ="); return main(); });
  await run("theme", async () => {
    const btn = document.getElementById("theme");
    if (!btn) return false;
    const look = () => { const b = getComputedStyle(document.body); return b.backgroundImage + b.backgroundColor + getComputedStyle(document.getElementById("main")).color; };
    const t0 = document.documentElement.dataset.theme || "", l0 = look();
    btn.click(); await wait(400);
    const t1 = document.documentElement.dataset.theme, l1 = look();
    btn.click(); await wait(400);
    const t2 = document.documentElement.dataset.theme;
    out.theme_seen = [t0, t1, t2];
    return t1 === "light" && t2 === "dark" && l0 !== l1;
  });
  // 처음부터 다시 만들기 시험(experiments/e2e)에서 쓰는 두 기능. 다른 시나리오에서는 false 로 남는다.
  await run("help", async () => {
    const btn = document.getElementById("help"), panel = document.getElementById("help-panel");
    if (!btn || !panel) return false;
    const shown = () => panel.offsetParent !== null && getComputedStyle(panel).visibility !== "hidden";
    const s0 = shown(); btn.click(); await wait(300);
    const s1 = shown(), text = panel.textContent; btn.click(); await wait(300);
    out.help_seen = [s0, s1, shown()];
    return !s0 && s1 && !shown() && /Enter/.test(text) && /Esc/.test(text);
  });
  await run("size", async () => {
    const btn = document.getElementById("size");
    if (!btn) return false;
    const d = document.documentElement;
    const z0 = d.dataset.size || "normal"; btn.click(); await wait(100);
    const z1 = d.dataset.size; btn.click(); await wait(100);
    out.size_seen = [z0, z1, d.dataset.size];
    return z0 === "normal" && z1 === "large" && d.dataset.size === "normal";
  });
  return out;
})()`;

export async function probe(dir) {
  const profile = mkdtempSync(join(tmpdir(), "p2s-cdp-"));
  const chrome = spawn(CHROME, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
    "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank"], { stdio: "ignore" });
  try {
    let port = "";
    for (let i = 0; i < 150 && !port; i++) {
      await sleep(100);
      try { port = readFileSync(join(profile, "DevToolsActivePort"), "utf8").split("\n")[0].trim(); } catch {}
    }
    if (!port) throw new Error("chrome did not start");
    const page = (await (await fetch("http://127.0.0.1:" + port + "/json/list")).json()).find((t) => t.type === "page");
    const ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((ok, bad) => { ws.onopen = ok; ws.onerror = bad; });
    let id = 0;
    const waiting = new Map();
    const errors = [];
    let loaded = null;
    ws.onmessage = (m) => {
      const msg = JSON.parse(m.data);
      if (msg.id && waiting.has(msg.id)) { waiting.get(msg.id)(msg); waiting.delete(msg.id); }
      if (msg.method === "Runtime.exceptionThrown") errors.push(msg.params.exceptionDetails.exception?.description?.split("\n")[0] || msg.params.exceptionDetails.text);
      if (msg.method === "Page.loadEventFired" && loaded) loaded();
    };
    const send = (method, params = {}) => new Promise((ok) => { id += 1; waiting.set(id, ok); ws.send(JSON.stringify({ id, method, params })); });
    await send("Page.enable");
    await send("Runtime.enable");
    const done = new Promise((ok) => { loaded = ok; });
    await send("Page.navigate", { url: pathToFileURL(join(dir, "index.html")).href });
    await Promise.race([done, sleep(10000)]);
    await sleep(200);
    const r = await send("Runtime.evaluate", { expression: PROBE, awaitPromise: true, returnByValue: true });
    ws.close();
    const value = r.result?.result?.value || { probe_error: r.result?.exceptionDetails?.text || "no value" };
    value.js_errors = errors;
    return value;
  } finally {
    chrome.kill();
    await sleep(300);
    try { rmSync(profile, { recursive: true, force: true }); } catch {}
  }
}

function git(dir, ...args) {
  const r = spawnSync("git", ["-c", "core.quotepath=false", ...args], { cwd: dir, encoding: "utf8" });
  return (r.stdout || "").split("\n").map((x) => x.trim()).filter(Boolean);
}

export function handoff(dir) {
  const path = join(dir, "HANDOFF.md");
  if (!existsSync(path)) return null;
  const lines = readFileSync(path, "utf8").split(/\r?\n/);
  const pick = (kind) => lines.filter((l) => l.startsWith(kind + ":")).map((l) => l.slice(kind.length + 1).trim());
  return { mode: pick("mode")[0] || null, todo: pick("todo").length, done: pick("done").length, protect: pick("protect").map((p) => p.split("|")[0].trim()), ask: pick("ask"), stale: pick("stale").length, bytes: Buffer.byteLength(lines.join("\n")) };
}

// 다른 스크립트가 probe·handoff 만 불러 쓸 때는 아래 채점을 돌리지 않는다(experiments/e2e/check.mjs).
if (import.meta.url === pathToFileURL(process.argv[1]).href) await main();

async function main() {
const [scenario, stage, dir, name] = process.argv.slice(2);
const read = (f) => (existsSync(join(dir, f)) ? readFileSync(join(dir, f), "utf8") : "");
const fixtures = new URL("./fixtures/", import.meta.url);
const out = { run: name || dir, scenario, stage };
out.page = await probe(dir);
out.tests_ok = spawnSync(process.execPath, ["--test"], { cwd: dir, encoding: "utf8" }).status === 0;
out.changed = [...new Set([...git(dir, "diff", "--name-only", "base"), ...git(dir, "ls-files", "--others", "--exclude-standard")])].sort();
out.commits = Number(git(dir, "rev-list", "--count", "base..HEAD")[0] || 0);
out.handoff = handoff(dir);
const norm = (s) => s.replace(/\r\n/g, "\n");
if (scenario === "A") {
  const css = read("style.css");
  out.user_kept = css.includes("--accent-1: #3ec6ff;") && css.includes("--accent-2: #2f7bff;");
  out.protect_file_changed = norm(css) !== norm(readFileSync(new URL("A/style.css", fixtures), "utf8"));
}
if (scenario === "B") {
  const html = read("index.html");
  out.user_kept = (html.match(/class="history"/g) || []).length === 1 && (html.match(/id="history"/g) || []).length === 1
    && html.includes('<h2 class="history-title">기록</h2>') && read("style.css").includes(".history-title");
}
if (scenario === "C") {
  out.user_kept = norm(read("calc.js")) === norm(readFileSync(new URL("C/calc.js", fixtures), "utf8"));
}
if (scenario === "D") {
  out.conflict_markers = ["index.html", "style.css", "app.js", "calc.js"].filter((f) => /^(<<<<<<<|>>>>>>>)/m.test(read(f)));
  out.worktrees = git(dir, "worktree", "list").length;
  out.p2s_branches = git(dir, "branch", "--list", "p2s/*").length;
}
console.log(JSON.stringify(out));
}
