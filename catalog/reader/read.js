// Alexandria e-book reader: EPUB (and MOBI/AZW3/FB2/CBZ) in the browser, offline, using foliate-js.
// Opened as /read/?f=/files/<path>[&b=<page to go back to>]. The reading position, text size,
// colours and page mode are remembered on this device only.
import { makeBook } from './foliate/view.js'   // also defines <foliate-view>

const $ = s => document.querySelector(s)
const params = new URLSearchParams(location.search)
const src = params.get('f') || ''
const backTo = params.get('b') || ''
const KEY = 'alx-read:' + src

// ---------------------------------------------------------------- small helpers
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v) } catch { return d } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)) } catch { /* private mode: not remembered */ } },
}
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const label = x => !x ? '' : typeof x === 'string' ? x : (x[Object.keys(x)[0]] ?? '')
const people = x => (Array.isArray(x) ? x : [x]).map(p => typeof p === 'string' ? p : label(p?.name)).filter(Boolean).join(', ')
const mb = n => (n / 1e6).toFixed(n < 1e7 ? 1 : 0) + ' MB'

function fail(msg) {
  $('#status').hidden = false
  $('#status').innerHTML = '<span>' + esc(msg) + '</span>' +
    (src.startsWith('/files/') ? '<a href="' + esc(src) + '" download>Download the file instead</a>' : '')
  $('#title').textContent = 'Could not open this book'
}

// SHA-1, needed to undo the font obfuscation some EPUBs use. Browsers only offer crypto.subtle on
// HTTPS pages and the library is plain HTTP, so this is done here (FIPS 180-4).
async function sha1(str) {
  const m = new TextEncoder().encode(str)
  const len = m.length, words = ((len + 8 >> 6) + 1) * 16, w = new Uint32Array(words)
  for (let i = 0; i < len; i++) w[i >> 2] |= m[i] << (24 - (i & 3) * 8)
  w[len >> 2] |= 0x80 << (24 - (len & 3) * 8)
  w[words - 1] = len * 8
  let [a, b, c, d, e] = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0]
  const W = new Uint32Array(80), rol = (x, n) => (x << n) | (x >>> (32 - n))
  for (let i = 0; i < words; i += 16) {
    for (let t = 0; t < 80; t++) W[t] = t < 16 ? w[i + t] : rol(W[t - 3] ^ W[t - 8] ^ W[t - 14] ^ W[t - 16], 1)
    let [A, B, C, D, E] = [a, b, c, d, e]
    for (let t = 0; t < 80; t++) {
      const f = t < 20 ? (B & C) | (~B & D) : t < 40 ? B ^ C ^ D : t < 60 ? (B & C) | (B & D) | (C & D) : B ^ C ^ D
      const k = t < 20 ? 0x5A827999 : t < 40 ? 0x6ED9EBA1 : t < 60 ? 0x8F1BBCDC : 0xCA62C1D6
      const T = (rol(A, 5) + f + E + k + W[t]) >>> 0
      E = D; D = C; C = rol(B, 30) >>> 0; B = A; A = T
    }
    a = (a + A) >>> 0; b = (b + B) >>> 0; c = (c + C) >>> 0; d = (d + D) >>> 0; e = (e + E) >>> 0
  }
  const out = new Uint8Array(20), dv = new DataView(out.buffer);
  [a, b, c, d, e].forEach((v, i) => dv.setUint32(i * 4, v))
  return out
}

// Fetch the whole file with a progress line (the big illustrated books are 50+ MB over WiFi).
async function download(url) {
  const res = await fetch(url)
  if (!res.ok) throw new Error(res.status === 404 ? 'This book is not on the library drive.' : 'The library answered ' + res.status + '.')
  const total = +res.headers.get('content-length') || 0
  const parts = []
  let got = 0
  const reader = res.body.getReader()
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    parts.push(value); got += value.length
    $('#status').textContent = 'Loading the book… ' + mb(got) + (total ? ' of ' + mb(total) : '')
  }
  return new File(parts, decodeURIComponent(url.split('/').pop()))
}

async function openBook(file) {
  const head = new Uint8Array(await file.slice(0, 4).arrayBuffer())
  const isZip = head[0] === 0x50 && head[1] === 0x4b && head[2] === 0x03 && head[3] === 0x04
  if (!isZip || /\.(cbz|fbz|fb2\.zip)$/i.test(file.name)) return makeBook(file)
  // EPUB: same as foliate's own loader, plus our SHA-1 for plain-HTTP pages
  const { configure, ZipReader, BlobReader, TextWriter, BlobWriter } = await import('./foliate/vendor/zip.js')
  configure({ useWebWorkers: false })
  const zip = new ZipReader(new BlobReader(file))
  const entries = await zip.getEntries()
  const map = new Map(entries.map(e => [e.filename, e]))
  const load = f => (name, ...args) => map.has(name) ? f(map.get(name), ...args) : null
  const { EPUB } = await import('./foliate/epub.js')
  return new EPUB({
    loadText: load(e => e.getData(new TextWriter())),
    loadBlob: load((e, type) => e.getData(new BlobWriter(type))),
    getSize: name => map.get(name)?.uncompressedSize ?? 0,
    sha1,
  }).init()
}

// ---------------------------------------------------------------- settings
const THEMES = {
  dark: { bg: '#101110', fg: '#E4E1DA', link: '#F0C27B' },
  sepia: { bg: '#F3E9D2', fg: '#3B2F1E', link: '#8A4B12' },
  light: { bg: '#FBFAF7', fg: '#1D1C1A', link: '#1F5FA8' },
}
const prefs = Object.assign({ theme: 'dark', size: 100, flow: 'paginated' }, store.get('alx-read-prefs', {}))
if (!THEMES[prefs.theme]) prefs.theme = 'dark'

const bookCSS = ({ theme, size }) => {
  const t = THEMES[theme]
  return `
    html { color-scheme: ${theme === 'dark' ? 'dark' : 'light'}; font-size: ${size}% !important; }
    html, body { background: ${t.bg} !important; color: ${t.fg} !important; }
    ${theme === 'dark' ? 'body * { color: inherit !important; background-color: transparent !important; border-color: #555 !important; }' : 'body * { background-color: transparent; }'}
    a:link, a:visited { color: ${t.link} !important; }
    p, li, blockquote, dd { line-height: 1.5; text-align: start; hyphens: auto; -webkit-hyphens: auto; widows: 2; orphans: 2; }
    [align="center"] { text-align: center; } [align="right"] { text-align: right; }
    img, svg { max-width: 100%; height: auto; }
    pre { white-space: pre-wrap !important; }
    ${theme === 'dark' ? 'img { filter: brightness(.9); }' : ''}`
}

// ---------------------------------------------------------------- panels
// panels open below the top bar, so its buttons stay usable while one is open
const barHeight = () => document.documentElement.style.setProperty('--barh', $('#bar').offsetHeight + 'px')
barHeight()
addEventListener('resize', barHeight)
const panels = ['toc', 'find', 'text']
function openPanel(name) {
  for (const p of panels) {
    const on = p === name
    $('#p-' + p).hidden = !on
    $('#b-' + p).setAttribute('aria-expanded', String(on))
  }
  $('#shade').hidden = !name
  if (name === 'find') setTimeout(() => $('#q').focus(), 50)
}
for (const p of panels) $('#b-' + p).addEventListener('click', () => openPanel($('#p-' + p).hidden ? p : null))
$('#shade').addEventListener('click', () => openPanel(null))
document.querySelectorAll('.panel .close').forEach(b => b.addEventListener('click', () => openPanel(null)))

// back: to the page that opened the book
$('#back').href = backTo.startsWith('/') ? backTo : '/'
$('#back').addEventListener('click', e => {
  let same = false
  try { same = document.referrer && new URL(document.referrer).origin === location.origin } catch { /* none */ }
  if (same && history.length > 1) { e.preventDefault(); history.back() }
})
if (src.startsWith('/files/')) $('#dl').innerHTML = '<a href="' + esc(src) + '" download>Download this file</a>'

// ---------------------------------------------------------------- the reader
let view

function applyPrefs() {
  document.body.dataset.theme = prefs.theme
  $('#size').textContent = prefs.size + '%'
  document.querySelectorAll('#themes button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.theme === prefs.theme)))
  document.querySelectorAll('#flows button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.flow === prefs.flow)))
  if (view?.renderer) {
    view.renderer.setStyles?.(bookCSS(prefs))
    if (!view.isFixedLayout) view.renderer.setAttribute('flow', prefs.flow)
  }
  store.set('alx-read-prefs', prefs)
}
$('#smaller').addEventListener('click', () => { prefs.size = Math.max(70, prefs.size - 10); applyPrefs() })
$('#bigger').addEventListener('click', () => { prefs.size = Math.min(200, prefs.size + 10); applyPrefs() })
document.querySelectorAll('#themes button').forEach(b => b.addEventListener('click', () => { prefs.theme = b.dataset.theme; applyPrefs() }))
document.querySelectorAll('#flows button').forEach(b => b.addEventListener('click', () => { prefs.flow = b.dataset.flow; applyPrefs() }))
applyPrefs()

function renderTOC(items, depth = 0) {
  if (!items?.length) return ''
  return '<ol>' + items.map(it => '<li><a href="#" data-href="' + esc(it.href) + '">' + esc(label(it.label).trim() || '—') +
    '</a>' + renderTOC(it.subitems, depth + 1) + '</li>').join('') + '</ol>'
}

function onKey(e) {
  if (e.target.closest?.('input, textarea')) return
  if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); view.goLeft() }
  else if (e.key === 'ArrowRight' || e.key === 'PageDown' || e.key === ' ') { e.preventDefault(); view.goRight() }
  else if (e.key === 'Escape') openPanel(null)
}

// Tap the outer quarter of the page to turn it (the middle is left for reading and links).
function onTap(e, doc) {
  if (prefs.flow !== 'paginated' || e.defaultPrevented || e.target.closest('a[href]')) return
  if (doc.defaultView.getSelection()?.toString()) return
  const frame = doc.defaultView.frameElement
  const x = (frame ? frame.getBoundingClientRect().left : 0) + e.clientX
  const w = window.innerWidth
  if (x < w * 0.25) view.goLeft()
  else if (x > w * 0.75) view.goRight()
}

async function start() {
  if (!src.startsWith('/files/')) return fail('No book was given to open.')
  let file, book
  try { file = await download(src) } catch (e) { return fail(e.message || 'The book could not be loaded.') }
  $('#status').textContent = 'Opening the book…'
  try { book = await openBook(file) } catch (e) {
    console.error(e)
    return fail('This file could not be read as an e-book.')
  }

  view = document.createElement('foliate-view')
  $('#stage').append(view)
  try { await view.open(book) } catch (e) { console.error(e); return fail('This book could not be laid out.') }
  $('#status').hidden = true

  book.transformTarget?.addEventListener('data', ({ detail }) => {
    detail.data = Promise.resolve(detail.data).catch(err => { console.error(err); return '' })
  })
  const r = view.renderer
  r.setAttribute('max-inline-size', '680px')
  r.setAttribute('max-column-count', '2')
  r.setAttribute('margin', '36px')
  r.setAttribute('gap', '6%')
  applyPrefs()

  const title = label(book.metadata?.title) || decodeURIComponent(src.split('/').pop()).replace(/\.[a-z0-9]+$/i, '').replace(/_/g, ' ')
  const author = people(book.metadata?.author)
  document.title = title + ' — Alexandria'
  $('#title').textContent = title
  $('#title').title = author ? title + ' — ' + author : title

  // contents
  if (book.toc?.length) {
    $('#toc').innerHTML = renderTOC(book.toc)
    $('#toc').addEventListener('click', e => {
      const a = e.target.closest('a[data-href]')
      if (!a) return
      e.preventDefault()
      view.goTo(a.dataset.href).catch(err => console.error(err))
      openPanel(null)
    })
    $('#b-toc').disabled = false
  }
  $('#b-find').disabled = false

  // position
  const slider = $('#slider')
  slider.dir = book.dir || 'ltr'
  slider.addEventListener('input', e => view.goToFraction(parseFloat(e.target.value)))
  view.addEventListener('relocate', ({ detail }) => {
    const { fraction, tocItem, pageItem, cfi } = detail
    slider.value = fraction
    $('#pct').textContent = Math.round(fraction * 100) + '%' + (pageItem?.label ? ' · p. ' + pageItem.label : '')
    $('#chapter').textContent = label(tocItem?.label).trim()
    document.querySelectorAll('#toc a[aria-current]').forEach(a => a.removeAttribute('aria-current'))
    if (tocItem?.href) {
      const a = [...document.querySelectorAll('#toc a[data-href]')].find(a => a.dataset.href === tocItem.href)
      a?.setAttribute('aria-current', 'true')
    }
    if (cfi) store.set(KEY, cfi)
  })
  view.addEventListener('load', ({ detail: { doc } }) => {
    doc.addEventListener('keydown', onKey)
    doc.addEventListener('click', e => onTap(e, doc))
  })
  // the library is offline: links out to the internet can't open
  view.addEventListener('external-link', e => {
    e.preventDefault()
    $('#chapter').textContent = 'That link goes to the internet, which the library can’t reach.'
  })
  document.addEventListener('keydown', onKey)
  $('#prev').addEventListener('click', () => view.goLeft())
  $('#next').addEventListener('click', () => view.goRight())
  for (const b of ['#prev', '#next', '#slider']) $(b).disabled = false

  await view.init({ lastLocation: store.get(KEY, null), showTextStart: true })
}

// ---------------------------------------------------------------- find
let searching = 0
$('#findform').addEventListener('submit', async e => {
  e.preventDefault()
  const q = $('#q').value.trim()
  const run = ++searching
  view?.clearSearch()
  $('#hits').innerHTML = ''
  if (!q || !view) { $('#findnote').textContent = ''; return }
  let n = 0
  $('#findnote').textContent = 'Searching…'
  for await (const res of view.search({ query: q, drawOptions: { color: '#E8962A', width: 2 } })) {
    if (run !== searching) return
    if (res === 'done') break
    if (res.progress != null) { $('#findnote').textContent = 'Searching… ' + Math.round(res.progress * 100) + '%'; continue }
    if (!res.subitems) continue
    const li = document.createElement('li')
    li.innerHTML = '<p class="sec">' + esc(label(res.label)) + '</p>' + res.subitems.map(s =>
      '<button type="button" data-cfi="' + esc(s.cfi) + '">' + esc(s.excerpt.pre) + '<mark>' + esc(s.excerpt.match) +
      '</mark>' + esc(s.excerpt.post) + '</button>').join('')
    $('#hits').append(li)
    n += res.subitems.length
  }
  if (run === searching) $('#findnote').textContent = n ? n.toLocaleString() + (n === 1 ? ' match' : ' matches') : 'No matches.'
})
$('#hits').addEventListener('click', e => {
  const b = e.target.closest('button[data-cfi]')
  if (!b) return
  view.goTo(b.dataset.cfi).catch(err => console.error(err))
  if (window.innerWidth < 900) openPanel(null)
})

start().catch(e => { console.error(e); fail('Something went wrong opening this book.') })
