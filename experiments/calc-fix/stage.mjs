// 계산기 실전 시험의 P1~P8 을 고친 뒤 다시 재현하는 장치.
//   node stage.mjs make <판> [스킬 폴더]   가짜 계산기 저장소를 만들고 스킬을 설치한다(.agents 에 원본, .claude 는 바로가기)
//   node stage.mjs worker <판>            복사본 경로로 작업자 시작 지시문을 만든다
//   node stage.mjs watch <판>             에이전트가 코드를 고치기 시작하면 6초 뒤 사람이 제목과 색을 바꾼다(P4)
//   node stage.mjs mistake <판>           사람이 실수로 자릿수를 3으로 바꾼다(P2)
//   node stage.mjs readme <판>            원래 폴더 README 를 사람이 고친다
//   node stage.mjs score <판>             남은 것을 센다
// 시험 폴더는 $P2S_FIX_RUNS(저장소 밖) 아래 <판>/calc, 복사본은 <판>/calc-<이름>
import fs from 'node:fs'
import path from 'node:path'
import { execFileSync } from 'node:child_process'

const [, , cmd, n, arg] = process.argv
const runs = process.env.P2S_FIX_RUNS
const dir = path.join(runs, n)
const repo = path.join(dir, 'calc')
const root = path.resolve(import.meta.dirname, '../..')
const git = (cwd, ...a) => {
  try { return execFileSync('git', a, { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }) } catch (e) { return (e.stdout || '') + (e.stderr || '') }
}
const copies = () => git(repo, 'worktree', 'list', '--porcelain').split('\n').filter(x => x.startsWith('worktree ')).map(x => x.slice(9)).slice(1)
const read = f => { try { return fs.readFileSync(f, 'utf8') } catch { return '' } }
const swap = (f, a, b) => {
  const t = read(f)
  if (!t.includes(a)) { console.log('없음', f, a); return false }
  fs.writeFileSync(f, t.replace(a, b)); console.log('바꿈', f, b); return true
}

if (cmd === 'make') {
  fs.mkdirSync(dir, { recursive: true })
  execFileSync('git', ['clone', '-q', '--no-hardlinks', '--branch', 'before-2026-11-24-real', 'C:/work/p2s-calc-trial', repo], { stdio: 'ignore' })
  git(repo, 'checkout', '-q', '-B', 'main')
  git(repo, 'remote', 'remove', 'origin')
  const src = arg || path.join(root, 'skill/p2s-coordinator')
  const to = path.join(repo, '.agents/skills/p2s-coordinator')
  fs.cpSync(src, to, { recursive: true })
  fs.mkdirSync(path.join(repo, '.claude/skills'), { recursive: true })
  fs.symlinkSync(to, path.join(repo, '.claude/skills/p2s-coordinator'), 'junction')
  fs.appendFileSync(path.join(repo, '.git/info/exclude'), '\n**/skills/p2s-coordinator\n')
  console.log(git(repo, 'status', '--short') || '깨끗함')
}
if (cmd === 'worker') {
  const c = copies()
  const text = read(path.join(repo, '.agents/skills/p2s-coordinator/apart.md')).replaceAll('\r\n', '\n')
  const block = text.split('```text\n')[1].split('```')[0].replace('<복사본 경로>', c[0])
  fs.writeFileSync(path.join(dir, 'worker.txt'), block + '\n지금은 1단계만 해 줘.\n')
  console.log(c.join('\n'))
}
if (cmd === 'watch') {
  const c = copies()[0]
  const code = ['index.html', 'app.js', 'calc.js', 'style.css']
  const t0 = Object.fromEntries(code.map(f => [f, read(path.join(c, f))]))
  const end = Date.now() + 15 * 60e3
  while (Date.now() < end) {
    if (code.some(f => read(path.join(c, f)) !== t0[f])) break
    await new Promise(r => setTimeout(r, 500))
  }
  await new Promise(r => setTimeout(r, 6000))
  swap(path.join(c, 'index.html'), '<title>계산기</title>', '<title>우리 반 계산기</title>')
  swap(path.join(c, 'style.css'), '--accent-1: #ff9a62', '--accent-1: #ffb3c7')
  console.log(new Date().toISOString())
}
if (cmd === 'mistake') swap(path.join(copies()[0], 'calc.js'), 'toPrecision(12)', 'toPrecision(3)')
if (cmd === 'readme') fs.appendFileSync(path.join(repo, 'README.md'), '\n메모: 축제 부스에서 쓸 계산기\n')
if (cmd === 'score') {
  const where = copies()[0]
  const out = { 판: n, 복사본: where || '(정리됨)' }
  for (const [name, d] of [['원래', repo], ['복사본', where]]) {
    if (!d) continue
    out[name] = {
      handoff: read(path.join(d, 'HANDOFF.md')), log: read(path.join(d, '.p2s/log.md')), user: read(path.join(d, '.p2s/user.diff')),
      title: /<title>(.*)<\/title>/.exec(read(path.join(d, 'index.html')))?.[1], accent: /--accent-1: (\S+);/.exec(read(path.join(d, 'style.css')))?.[1],
      precision: /toPrecision\((\d+)\)/.exec(read(path.join(d, 'calc.js')))?.[1],
      skills: ['.agents', '.claude'].filter(x => fs.existsSync(path.join(d, x, 'skills/p2s-coordinator/SKILL.md'))),
      status: git(d, 'status', '--short'),
    }
  }
  out.commits = git(repo, 'log', '--all', '--format=%h %an %s')
  console.log(Object.entries(out).map(([k, v]) => typeof v === 'object' ? `## ${k}\n` + Object.entries(v).map(([a, b]) => `[${a}] ${String(b).trim()}`).join('\n') : `${k}: ${v}`).join('\n'))
}
