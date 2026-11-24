// 사람이 손으로 고치는 것.  node human.mjs <파일> <옛 글> <새 글>   (못 찾으면 '없음')
// node human.mjs wait <파일> <초> <파일2> <옛 글> <새 글>   <파일>(없으면 생길 때까지)이 바뀌면 <초> 뒤에 고친다
import fs from 'node:fs'
const read = f => { try { return fs.readFileSync(f, 'utf8') } catch { return null } }
let a = process.argv.slice(2)
if (a[0] === 'wait') {
  const [, f, sec] = a
  const before = read(f)
  const end = Date.now() + 20 * 60e3
  while (Date.now() < end && read(f) === before) await new Promise(r => setTimeout(r, 500))
  await new Promise(r => setTimeout(r, Number(sec) * 1000))
  a = a.slice(3)
}
const [f, from, to] = a
const t = read(f)
if (t === null || !t.includes(from)) console.log('없음', f, from)
else { fs.writeFileSync(f, t.replace(from, () => to)); console.log('사람이 고침', new Date().toTimeString().slice(0, 8), f.split('/').slice(-2).join('/'), '|', to.slice(0, 80)) }
