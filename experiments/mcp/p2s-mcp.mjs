#!/usr/bin/env node
// p2s 를 MCP 도구로 내놓는 시험용 서버. Node 만 있으면 돈다(설치할 것 없음).
//   node p2s-mcp.mjs one    도구 하나: p2s(command, args)
//   node p2s-mcp.mjs each   명령마다 도구 하나: p2s_start, p2s_finish, ...
// 하는 일은 `git p2s <명령> <인자>` 와 같다. 스크립트(p2s-snap.sh)를 git 이 함께 주는 sh 로 부른다.
// 그래서 `git p2s setup`(.git 에 쓰기)이 없어도 된다.
// 폴더: P2S_DIR, 없으면 서버가 뜬 폴더. 스크립트: P2S_SCRIPT, 없으면 스킬 폴더의 것.
import { spawnSync } from "node:child_process";
import { createInterface } from "node:readline";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const SCRIPT = (process.env.P2S_SCRIPT || resolve(here, "../../skill/p2s-coordinator/p2s-snap.sh")).replace(/\\/g, "/");
const DIR = process.env.P2S_DIR || process.cwd();
// 작업 중 표시의 '나'. 셸에서는 에이전트 세션 id 를 쓰지만 MCP 서버에는 그것이 오지 않는다. 서버 하나를 한 사람으로 본다
const ME = process.env.P2S_ME || `mcp-${process.pid}`;
const MODE = process.argv[2] === "each" ? "each" : "one";

const str = (description) => ({ type: "string", description });
const list = (description) => ({ type: "array", items: { type: "string" }, description });
const COMMANDS = ["start", "finish", "find", "record", "user", "clear", "note", "log", "busy", "wait", "free"];

// each: 명령마다 도구. args 는 받은 값을 `git p2s` 인자 차례로 바꾼다
const EACH = {
  start: { d: "이어받을 때 맨 먼저 한 번. HANDOFF.md(todo 에 번호), 사용자가 고친 것, 지난 결정, git status 를 한 번에 보여 준다", p: { words: list("할 일의 낱말(지난 결정 찾기에 씀)") }, a: (x) => x.words || [] },
  finish: { d: "todo 를 끝냈을 때 한 번. todo 를 done 으로 바꾸고 check 를 적고 기록한다", p: { todo: str("todo 번호. 여럿이면 1,2, todo 에 없던 일이면 0"), done: str("한 일"), untested: str("사람이 쓰는 대로 해 보지 않은 것. 다 해 봤으면 없음") }, r: ["todo", "done", "untested"], a: (x) => [x.todo, x.done, x.untested] },
  find: { d: "다음 답을 시작할 때. 지난 기록 뒤 바뀐 것을 사용자가 고친 것으로 보여 준다", p: {}, a: () => [] },
  record: { d: "파일을 고치고 finish 를 안 한 답을 마칠 때. 지금 상태를 기록한다", p: {}, a: () => [] },
  user: { d: "이번 답에서 바뀐 것 가운데 내가 쓰지 않은 줄을 사용자 것으로 옮긴다", p: { file: str("파일"), line: str("그 줄의 글") }, r: ["file", "line"], a: (x) => [x.file, x.line] },
  clear: { d: "넘기며 protect 에 적은 뒤, 모아 둔 사용자 것을 비운다", p: {}, a: () => [] },
  note: { d: "사용자가 새로 정한 것을 지난 기록에 한 줄 적는다", p: { text: str("주제: 정한 것. 까닭: …") }, r: ["text"], a: (x) => [x.text] },
  log: { d: "지난 결정 찾기", p: { words: list("찾을 낱말. ['--all'] 이면 모두") }, a: (x) => x.words || [] },
  busy: { d: "고치기 전에 고칠 파일을 작업 중으로 표시한다. 다른 에이전트와 겹치면 알린다. 파일 없이 부르면 누가 작업 중인지 보여 준다", p: { files: list("고칠 파일"), task: str("할 일") }, a: (x) => [...(x.files || []), ...(x.task ? [x.task] : [])] },
  wait: { d: "그 파일이 빌 때까지 기다렸다가 내 것으로 표시한다", p: { files: list("파일"), seconds: { type: "number", description: "기본 100" } }, r: ["files"], a: (x) => [...x.files, ...(x.seconds ? [String(x.seconds)] : [])] },
  free: { d: "내 작업 중 표시를 푼다. all 이면 모두", p: { all: { type: "boolean" } }, a: (x) => (x.all ? ["all"] : []) },
};

function tools() {
  if (MODE === "one") {
    return [{
      name: "p2s",
      description: "p2s-coordinator 명령. `git p2s <command> <args...>` 와 같다. 무엇을 언제 부를지는 시작 지시문이나 p2s-coordinator 스킬 글을 따른다.",
      inputSchema: { type: "object", properties: { command: { type: "string", enum: COMMANDS }, args: list("인자를 차례로") }, required: ["command"] },
    }];
  }
  return Object.entries(EACH).map(([k, v]) => ({
    name: `p2s_${k}`,
    description: v.d,
    inputSchema: { type: "object", properties: v.p, ...(v.r ? { required: v.r } : {}) },
  }));
}

function run(cmd, args) {
  const r = spawnSync("git", ["-c", `alias.p2s=!sh '${SCRIPT}'`, "p2s", cmd, ...args.map(String)], {
    cwd: DIR, encoding: "utf8", env: { ...process.env, P2S_ME: ME }, timeout: 300_000,
  });
  const text = ((r.stdout || "") + (r.stderr || "")).trim() || (r.error ? String(r.error) : "(출력 없음)");
  return { content: [{ type: "text", text }], isError: r.status !== 0 };
}

function call(name, x = {}) {
  if (MODE === "one" && name === "p2s") {
    if (!COMMANDS.includes(x.command)) return { content: [{ type: "text", text: `모르는 명령: ${x.command}` }], isError: true };
    return run(x.command, x.args || []);
  }
  const k = name.replace(/^p2s_/, "");
  if (MODE === "each" && EACH[k]) return run(k, EACH[k].a(x));
  return { content: [{ type: "text", text: `모르는 도구: ${name}` }], isError: true };
}

const send = (m) => process.stdout.write(JSON.stringify(m) + "\n");
createInterface({ input: process.stdin }).on("line", (line) => {
  let m;
  try { m = JSON.parse(line); } catch { return; }
  if (m.id === undefined) return; // 알림
  const ok = (result) => send({ jsonrpc: "2.0", id: m.id, result });
  switch (m.method) {
    case "initialize":
      return ok({ protocolVersion: m.params?.protocolVersion || "2025-06-18", capabilities: { tools: {} }, serverInfo: { name: "p2s", version: "0.0.1" } });
    case "ping":
      return ok({});
    case "tools/list":
      return ok({ tools: tools() });
    case "tools/call":
      return ok(call(m.params?.name, m.params?.arguments));
    default:
      return send({ jsonrpc: "2.0", id: m.id, error: { code: -32601, message: `없는 메서드: ${m.method}` } });
  }
});
