// 합친 계산기를 크롬(headless)에서 눌러 본다. 사용: node probe_merged.mjs <폴더> [스크린샷.png]
// 공학용 버튼·키보드가 되는지, 캐릭터가 누름·답·오류에 반응하는지, 둘이 겹쳐 가리지 않는지 본다.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const [dir, shot] = process.argv.slice(2);

const PROBE = String.raw`(async () => {
  const out = {};
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const key = (k) => { const b = document.querySelector('[data-key="' + k + '"]'); if (!b) throw new Error("no key " + k); b.click(); };
  const seq = async (s) => { for (const k of s.split(" ")) { key(k); await wait(20); } };
  const main = () => document.getElementById("main").textContent.trim();
  const ch = () => { const c = document.querySelector(".calc-character"); return c ? c.className : null; };
  const run = async (name, s) => { try { key("C"); await seq(s); out[name] = main(); } catch (e) { out[name] = "ERR " + e.message; } };
  await run("sin30", "3 0 sin");
  await run("pow", "2 ^ 1 0 =");
  await run("paren", "( 2 + 3 ) * 4 =");
  await run("fact", "5 fact");
  await run("sqrt", "9 sqrt");
  await run("pi", "pi");
  try { key("C"); key("angle"); out.angle_label = document.querySelector('[data-key="angle"]').textContent.trim(); key("angle"); } catch (e) { out.angle_label = "ERR " + e.message; }
  key("C");
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "2" }));
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "^" }));
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "3" }));
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
  out.kbd_pow = main();
  out.character_exists = !!document.querySelector(".calc-character");
  key("C"); key("7"); out.char_tap = ch();
  await seq("1 + 1 ="); out.char_answer = ch();
  await seq("C 1 / 0 ="); out.char_error = ch();
  const c = document.querySelector(".calc-character"), k = document.querySelector(".keys");
  if (c && k) {
    const a = c.getBoundingClientRect(), b = k.getBoundingClientRect();
    out.char_box = [Math.round(a.left), Math.round(a.top), Math.round(a.width), Math.round(a.height)];
    out.char_overlaps_keys = !(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom);
  }
  out.sci_keys = document.querySelectorAll(".keys.sci [data-key]").length;
  return out;
})()`;

const profile = mkdtempSync(join(tmpdir(), "p2s-cdp-"));
const chrome = spawn(CHROME, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--remote-debugging-port=0", "--user-data-dir=" + profile, "--window-size=900,1000", "about:blank"], { stdio: "ignore" });
try {
  let port = "";
  for (let i = 0; i < 150 && !port; i++) {
    await sleep(100);
    try { port = readFileSync(join(profile, "DevToolsActivePort"), "utf8").split("\n")[0].trim(); } catch {}
  }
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
  await sleep(300);
  if (shot) {
    const s = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(shot, Buffer.from(s.result.data, "base64"));
  }
  const r = await send("Runtime.evaluate", { expression: PROBE, awaitPromise: true, returnByValue: true });
  ws.close();
  const value = r.result?.result?.value || { probe_error: r.result?.exceptionDetails?.text || "no value" };
  value.js_errors = errors;
  console.log(JSON.stringify(value));
} finally {
  chrome.kill();
  await sleep(300);
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
}
