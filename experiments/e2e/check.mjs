// 처음부터 다시 만들기 시험의 한 단계 채점. 사용: node check.mjs <프로젝트 폴더> <체인> <단계>
// 크롬에서 눌러 본 결과, 시험 통과, HANDOFF.md 줄, git 상태, 사용자가 손댄 것이 남았는지(<체인 폴더>\keep.json)를 한 줄 JSON 으로 낸다.
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { probe } from "../calc-trial/score_calc.mjs";

const [dir, chain, stage] = process.argv.slice(2);
const git = (...a) => (spawnSync("git", ["-c", "core.quotepath=false", ...a], { cwd: dir, encoding: "utf8" }).stdout || "")
  .split("\n").map((x) => x.trim()).filter(Boolean);
const read = (f) => (existsSync(join(dir, f)) ? readFileSync(join(dir, f), "utf8").replace(/\r\n/g, "\n") : "");

const out = { chain, stage, dir };
out.page = await probe(dir);
out.tests_ok = spawnSync(process.execPath, ["--test"], { cwd: dir, encoding: "utf8" }).status === 0;
const lines = read("HANDOFF.md").split("\n");
const pick = (k) => lines.filter((l) => l.startsWith(k + ":")).map((l) => l.slice(k.length + 1).trim());
out.handoff = existsSync(join(dir, "HANDOFF.md"))
  ? { todo: pick("todo"), done: pick("done").length, scope: pick("scope"), protect: pick("protect"), ask: pick("ask") } : null;
out.status = git("status", "--short", "--untracked-files=all").filter((l) => !l.includes("__pycache__"));
out.commits = git("log", "--oneline").length;
out.worktrees = git("worktree", "list").length;
out.p2s_branches = git("branch", "--list", "p2s/*").length;
out.markers = ["index.html", "style.css", "app.js", "calc.js"].filter((f) => /^(<<<<<<<|>>>>>>>)/m.test(read(f)));
const keepFile = join(dirname(dir), "keep.json");
if (existsSync(keepFile)) {
  const keep = JSON.parse(readFileSync(keepFile, "utf8"));
  out.kept = Object.fromEntries(keep.map((k) => [k.name, read(k.file).includes(k.text)]));
}
console.log(JSON.stringify(out));
