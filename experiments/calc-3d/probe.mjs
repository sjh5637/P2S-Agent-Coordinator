// 3D 계산기를 크롬에서 진짜 마우스·키보드로 눌러 본다.  node probe.mjs <계산기 폴더> <스크린샷 앞이름>
import { spawn } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const sleep = ms => new Promise(r => setTimeout(r, ms))
const [dir, shot] = process.argv.slice(2)
const PAGE = `window.__p = {
  vis: e => { const r = e.getBoundingClientRect(); return r.width > 4 && r.height > 4 && getComputedStyle(e).visibility !== 'hidden' },
  key(names) { const all = [...document.querySelectorAll('button')].filter(this.vis);
    return all.find(b => names.includes(b.dataset.key)) || all.find(b => names.includes(b.textContent.trim())) },
  named(re) { return [...document.querySelectorAll('button, [role=button], input[type=checkbox], label')].filter(this.vis).find(b => re.test((b.getAttribute('aria-label') || '') + ' ' + (b.title || '') + ' ' + b.textContent + ' ' + b.id + ' ' + b.className)) },
  at(e) { if (!e) return null; e.scrollIntoView({ block: 'nearest' }); const r = e.getBoundingClientRect(); const x = r.x + r.width / 2, y = r.y + r.height / 2; const t = document.elementFromPoint(x, y); return { x, y, hit: !!t && (t === e || e.contains(t)) } },
  main: () => document.getElementById('main')?.textContent.trim(),
  hist() { const c = [...document.querySelectorAll('[id*=history i], [class*=history i], [id*=log i], [class*=log i], [class*=record i], [id*=record i]')]; const li = c.flatMap(e => [...e.querySelectorAll('li, button')]).filter(e => /[=0-9]/.test(e.textContent) && !/지우|clear|기록/.test(e.textContent)); return [...new Set(li.map(e => e.closest('li') || e))].map(e => e.textContent.trim().replace(/\\s+/g, ' ')) },
}; 1`
const NAMES = {
  '(': ['(', 'lparen', 'open'], ')': [')', 'rparen', 'close'], '√': ['sqrt', '√', 'root', 'r'], '²': ['sq', 'x²', 'square', '^', '²', 'x^2', 'pow2', 'sqr'],
  '*': ['*', '×'], '/': ['/', '÷'], '=': ['='], C: ['C', 'AC'],
}
const profile = mkdtempSync(join(tmpdir(), 'p2s-3d-'))
const chrome = spawn(CHROME, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=0', '--user-data-dir=' + profile, '--window-size=1200,1000', 'about:blank'], { stdio: 'ignore' })
const out = {}
try {
  let port = ''
  for (let i = 0; i < 150 && !port; i++) { await sleep(100); try { port = readFileSync(join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0].trim() } catch {} }
  const page = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).find(t => t.type === 'page')
  const ws = new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((ok, bad) => { ws.onopen = ok; ws.onerror = bad })
  let id = 0, loaded = null
  const waiting = new Map(), errors = []
  ws.onmessage = m => {
    const msg = JSON.parse(m.data)
    if (msg.id && waiting.has(msg.id)) { waiting.get(msg.id)(msg); waiting.delete(msg.id) }
    if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.exception?.description?.split('\n')[0] || msg.params.exceptionDetails.text)
    if (msg.method === 'Page.loadEventFired' && loaded) loaded()
  }
  const send = (method, params = {}) => new Promise(ok => { id++; waiting.set(id, ok); ws.send(JSON.stringify({ id, method, params })) })
  const ev = async e => { const r = await send('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true }); return r.result?.result?.value }
  const open = async () => {
    const done = new Promise(ok => { loaded = ok })
    await send('Page.navigate', { url: pathToFileURL(join(dir, 'index.html')).href })
    await Promise.race([done, sleep(8000)]); await sleep(900); await ev(PAGE)
  }
  const mouse = async (x, y) => {
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y }); await sleep(60)
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 }); await sleep(30)
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 }); await sleep(60)
  }
  const click = async expr => {
    let a = await ev(`window.__p.at(${expr})`)
    if (!a) return 'none'
    // 마우스를 따라 기우는 계산기는 다가가면 버튼이 움직인다. 사람처럼 따라가서 누른다
    for (let i = 0; i < 4; i++) {
      await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: a.x, y: a.y }); await sleep(i ? 220 : 40)
      const b = await ev(`window.__p.at(${expr})`)
      if (!b || Math.hypot(b.x - a.x, b.y - a.y) < 2) { a = b || a; break }
      a = b
    }
    await mouse(a.x, a.y)
    return a.hit ? 'ok' : 'hidden'
  }
  const key = k => click(`window.__p.key(${JSON.stringify(NAMES[k] || [k])})`)
  const type = async s => {
    const miss = []
    await key('C')
    for (const k of s) { const r = await key(k); if (r !== 'ok') miss.push(k + ':' + r) }
    return (await ev('window.__p.main()')) + (miss.length ? ' !' + miss.join(',') : '')
  }
  const press = async s => {
    for (const k of s) {
      const p = k === '\n' ? { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 } : { key: k, text: k }
      await send('Input.dispatchKeyEvent', { type: 'keyDown', ...p }); await send('Input.dispatchKeyEvent', { type: 'keyUp', ...p }); await sleep(25)
    }
    return ev('window.__p.main()')
  }
  await send('Page.enable'); await send('Runtime.enable')
  await open()
  out.title = await ev('document.title')
  out['7+8'] = await type('7+8=')
  out['(2+3)*4'] = await type('(2+3)*4=')
  out['√9 앞'] = await type('√9=')
  out['√9 앞 닫음'] = await type('√9)=')
  out['9√ 뒤'] = await type('9√=')
  out['5² '] = await type('5²=')
  out['7/0'] = await type('7/0=')
  out['1/3'] = await type('1/3=')
  await key('C')
  out['키보드 (2+3)*4'] = await press('(2+3)*4\n')
  for (const s of ['1+1=', '2+2=', '3+3=', '4+4=', '5+5=', '6+6=']) await type(s)
  const h = await ev('window.__p.hist()'); out['기록 개수'] = h?.length; out['기록'] = h
  const all = await ev(`[...document.querySelectorAll('button')].filter(window.__p.vis).map(b => { const a = window.__p.at(b); return [(b.dataset.key || b.textContent.trim() || b.id).slice(0, 14), a.hit] })`)
  out['안 눌리는 버튼'] = all.filter(x => !x[1]).map(x => x[0]); out['버튼 수'] = all.length
  out['기록 누르기'] = await (async () => { await key('C'); const a = await ev(`(() => { const t = [...document.querySelectorAll('li, li button, [class*=history i] button, [id*=history i] button, [class*=log i] button')].filter(window.__p.vis).find(e => /10/.test(e.textContent) && /5/.test(e.textContent)); return t ? window.__p.at(t.querySelector('button') || t) : null })()`); if (!a) return 'none'; await mouse(a.x, a.y); await sleep(150); return ev('window.__p.main()') })()
  out['기록 지우기'] = await click(`(window.__p.named(/기록.*지우|지우기.*기록|clear.*(history|log)|(history|log).*clear/i) || [...document.querySelectorAll('button:not(.key)')].filter(window.__p.vis).find(b => /지우|비우|clear/i.test(b.textContent + (b.getAttribute('aria-label') || ''))))`); await sleep(400)
  out['지운 뒤 기록'] = (await ev('window.__p.hist()'))?.length; out['지웠어요 문구'] = await ev(`/지웠/.test(document.body.innerText)`)
  const tf = '[...document.querySelectorAll("body *")].map(e => getComputedStyle(e).transform).filter(x => /matrix3d/.test(x)).join()'
  const tilt = `(() => { const c = document.querySelector('.calc'); const m = e => new DOMMatrix(getComputedStyle(e).transform); const els = [c, ...c.parentElement.querySelectorAll('*')].filter(e => /matrix3d/.test(getComputedStyle(e).transform)); return els.slice(0, 400).map(e => { const k = m(e); return [Math.round(Math.asin(Math.max(-1, Math.min(1, -k.m13))) * 572.96) / 10, Math.round(Math.atan2(k.m23, k.m33) * 572.96) / 10] }).reduce((a, b) => [Math.max(a[0], Math.abs(b[0])), Math.max(a[1], Math.abs(b[1]))], [0, 0]) })()`
  await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 600, y: 480 }); await sleep(600); const t0 = await ev(tf); out['가운데 기울기(도)'] = await ev(tilt)
  const box = JSON.parse(await ev('JSON.stringify(document.querySelector(".calc").getBoundingClientRect())'))
  await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x + box.width * 0.95, y: Math.min(box.y + box.height * 0.1 + 5, 900) }); await sleep(900); const t1 = await ev(tf)
  out['마우스 따라 기움'] = t0 !== t1; out['구석 기울기(도)'] = await ev(tilt); out['3D'] = /matrix3d/.test(t1 || '') || (await ev(`[...document.querySelectorAll('*')].some(e => /matrix3d/.test(getComputedStyle(e).transform))`))
  const s1 = await send('Page.captureScreenshot', { format: 'png' }); writeFileSync(shot + '-1.png', Buffer.from(s1.result.data, 'base64'))
  const look = `JSON.stringify([getComputedStyle(document.body).backgroundColor, getComputedStyle(document.body).backgroundImage.slice(0, 80), getComputedStyle(document.documentElement).getPropertyValue('--bg-1'), document.documentElement.dataset.theme || '', document.body.className, document.documentElement.className, getComputedStyle(document.getElementById('main')).color])`
  const before = await ev(look)
  out['테마 버튼'] = await click('window.__p.named(/테마|theme|☾|☀|🌙|밝|어두/i)'); await sleep(500)
  const after = await ev(look); out['테마 바뀜'] = before !== after
  const s2 = await send('Page.captureScreenshot', { format: 'png' }); writeFileSync(shot + '-2.png', Buffer.from(s2.result.data, 'base64'))
  await open(); out['테마 기억'] = (await ev(look)) === after || (await ev(look)) !== before
  out['그림'] = await ev(`[...new Set(performance.getEntriesByType('resource').map(x => x.name.split('/').pop()).filter(x => /png/.test(x)))].sort()`)
  out['= 버튼 모서리'] = await ev(`getComputedStyle(window.__p.key(['='])).borderRadius`)
  out['글자'] = await ev(`document.querySelector('.hint')?.textContent`)
  out['JS 오류'] = errors
  ws.close()
} finally { chrome.kill(); await sleep(300); try { rmSync(profile, { recursive: true, force: true }) } catch {} }
for (const [k, v] of Object.entries(out)) console.log(k.padEnd(18), JSON.stringify(v))
