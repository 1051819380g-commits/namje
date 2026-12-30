// 학교 배치도 — 학교마다 자기 Cloudflare 계정에서 도는 판. 화면 파일은 public/, 학교 자료는 이 Worker에 딸린 저장소(Durable Object, SQLite) 한 곳에 있다.
// 저장소의 이름표(k)는 PC 설치판의 파일 이름과 같다(open.json, sec.json, photo/<16진수>.json …). 그래서 두 판의 자료 묶음(zip)을 서로 옮길 수 있다.
// 비밀 값: SETUP_KEY(처음 열 때 한 번 묻는 설치 암호), ANTHROPIC_API_KEY(선택: 평면도를 자기 Claude API로 읽을 때)
import { DurableObject } from 'cloudflare:workers';
import { SCHEMA, ask, tidy, MODEL } from './plan.js';
const VERSION = '0.3.1-시험';
const RELAY = 'https://namje.pages.dev/api/plan', MB = 1024 * 1024, CHUNK = MB;
const HEAD = { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'x-robots-tag': 'noindex' };
const json = (o, s = 200) => new Response(typeof o === 'string' ? o : JSON.stringify(o), { status: s, headers: HEAD }), fail = (s, m) => json({ error: m }, s);
const ID = /^[A-Za-z0-9_-]{1,80}$/, KEEP = /^(plan|open|sec|pub|tw|req)\.json$|^(photo|bak)\/[0-9a-f]+\.json$|^files\/[0-9a-f]+\.(pdf|txt)$/;
const enc = new TextEncoder(), dec = new TextDecoder(), hex = s => [...enc.encode(s)].map(b => b.toString(16).padStart(2, '0')).join(''), unhex = h => dec.decode(new Uint8Array((h.match(/../g) || []).map(x => parseInt(x, 16))));
const rand = n => [...crypto.getRandomValues(new Uint8Array(n))].map(b => b.toString(16).padStart(2, '0')).join('');
const hasKey = env => /^sk-/.test(env.ANTHROPIC_API_KEY || '');   // 비워 둘 수 없는 칸이면 none이라고 넣게 했다
const ipOf = r => r.headers.get('cf-connecting-ip') || '-', BLOCK = '암호를 여러 번 틀려 잠시 막혔습니다. 10분 뒤 다시 해 주세요';

export default {
  async fetch(req, env) {
    const p = new URL(req.url).pathname;
    if (!/^\/(db\/|api\/|plan\.js$)/.test(p)) return env.ASSETS.fetch(req);
    const school = env.SCHOOL.get(env.SCHOOL.idFromName('school'));
    return p === '/api/pc/read' && req.method === 'POST' ? readPlan(req, env, school) : school.fetch(req);
  }
};

// ── 평면도 한 층 읽기: 자기 API 키가 있으면 바로 Claude로, 없으면 초대 코드로 중계 서버에 맡긴다. 그림은 어디에도 저장하지 않는다 ──
async function readPlan(req, env, school) {
  const no = await school.gate(req.headers.get('x-pw') || '', ipOf(req)); if (no) return fail(403, no);
  const len = +req.headers.get('content-length') || 0; if (!len || len > 9 * MB) return fail(413, '그림이 너무 큽니다');
  const q = new URL(req.url).searchParams;
  try {
    if (!q.has('own')) {
      const r = await fetch(env.PLAN_URL || RELAY, { method: 'POST', body: req.body, headers: { 'content-type': 'application/json', 'content-length': String(len), 'x-plan-code': req.headers.get('x-plan-code') || '', 'user-agent': 'school-baechi-cloud' } });
      return /json/.test(r.headers.get('content-type') || '') ? new Response(r.body, { status: r.status, headers: HEAD }) : fail(502, '도면을 읽는 서버가 꺼져 있습니다');
    }
    if (!hasKey(env)) return fail(400, 'Claude API 키(ANTHROPIC_API_KEY)가 없습니다');
    const w = +q.get('w'), h = +q.get('h'), m = q.get('media'); if (!(w >= 100 && h >= 100 && w <= 2576 && h <= 2576) || !/^image\/(png|jpeg|webp)$/.test(m)) return fail(400, '그림 크기나 형식이 맞지 않습니다');
    // 본문은 그림(base64) 그대로다. 큰 글을 풀었다 묶지 않고 앞뒤만 붙여 흘려보낸다(무료 요금제의 처리 시간이 짧다)
    const mark = '@@IMG@@', body = JSON.stringify({ model: env.PLAN_MODEL || MODEL, max_tokens: 32000, output_config: { format: { type: 'json_schema', schema: SCHEMA } }, messages: [{ role: 'user', content: [{ type: 'image', source: { type: 'base64', media_type: m, data: mark }, transformations: { oversized_image: 'error' } }, { type: 'text', text: ask((q.get('floor') || '').slice(0, 30), w, h) }] }] });
    const [a, b] = body.split(mark).map(x => enc.encode(x)), pipe = new FixedLengthStream(a.length + len + b.length);
    const send = (async () => { let o = pipe.writable.getWriter(); await o.write(a); o.releaseLock(); await req.body.pipeTo(pipe.writable, { preventClose: true }); o = pipe.writable.getWriter(); await o.write(b); await o.close(); })();
    const [r] = await Promise.all([fetch(env.AI_URL || 'https://api.anthropic.com/v1/messages', { method: 'POST', body: pipe.readable, headers: { 'content-type': 'application/json', 'x-api-key': env.ANTHROPIC_API_KEY, 'anthropic-version': '2026-10-21' } }), send.catch(() => {})]);
    const o = await r.json().catch(() => ({}));
    if (!r.ok) return fail(502, r.status === 401 ? 'Claude API 키가 맞지 않습니다' : /credit/.test(o.error?.message || '') ? 'Claude API 크레딧이 부족합니다' : `Claude가 오류를 돌려주었습니다(${r.status})`);
    if (o.stop_reason === 'max_tokens') return fail(502, '한 층에 실이 너무 많습니다. 그림을 나눠 주세요');
    try { return json({ ok: tidy(JSON.parse(o.content.filter(c => c.type === 'text').map(c => c.text).join(''))) }); } catch (e) { return fail(502, '도면을 읽지 못했습니다. 더 또렷한 그림으로 해 주세요'); }
  } catch (e) { return fail(502, '도면을 읽는 서버에 닿지 못했습니다'); }
}

export class School extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env); this.sql = ctx.storage.sql; this.miss = new Map(); this.mem = new Map();
    this.sql.exec('CREATE TABLE IF NOT EXISTS doc(k TEXT, i INTEGER, v BLOB, PRIMARY KEY(k, i)); CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)');
    this.conf = JSON.parse(this.meta('conf') || '{}');
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair('p', 'p'));
  }
  // ── 저장: 1MB씩 나눠 담는다 ──
  meta(k, v) { if (v === undefined) return this.sql.exec('SELECT v FROM meta WHERE k = ?', k).toArray()[0]?.v; this.sql.exec('INSERT INTO meta VALUES(?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v', k, v); }
  raw(k) { const L = this.sql.exec('SELECT v FROM doc WHERE k = ? ORDER BY i', k).toArray(); if (!L.length) return null; if (L.length === 1) return new Uint8Array(L[0].v);
    const o = new Uint8Array(L.reduce((a, x) => a + x.v.byteLength, 0)); let n = 0; for (const x of L) { o.set(new Uint8Array(x.v), n); n += x.v.byteLength; } return o; }
  text(k) { const b = this.raw(k); return b ? dec.decode(b) : null; }
  del(k) { this.sql.exec('DELETE FROM doc WHERE k = ?', k); }
  put(k, v) { const b = typeof v === 'string' ? enc.encode(v) : v; this.del(k); for (let i = 0; i === 0 || i * CHUNK < b.length; i++) this.sql.exec('INSERT INTO doc VALUES(?, ?, ?)', k, i, b.slice(i * CHUNK, (i + 1) * CHUNK)); }
  has(k) { return this.sql.exec('SELECT 1 FROM doc WHERE k = ? LIMIT 1', k).toArray().length > 0; }
  keys(pre) { return this.sql.exec('SELECT DISTINCT k FROM doc WHERE k >= ? AND k < ?', pre, pre + '\uffff').toArray().map(x => x.k); }
  // 자주 읽는 다섯 가지는 메모리에 들고 있는다. rev = 바뀔 때마다 새로 붙는 표
  live(n) {
    if (!this.mem.has(n)) { let v;
      if (n === 'req') { const m = new Map(); for (const x of this.sql.exec("SELECT k, v FROM doc WHERE k >= 'req/' AND k < 'req0' ORDER BY k, i")) { const k = x.k.slice(4); m.set(k, (m.get(k) || '') + dec.decode(new Uint8Array(x.v), { stream: true })); }
        v = m.size ? '{' + [...m].map(([k, t]) => JSON.stringify(k) + ':' + t).join(',') + '}' : 'null'; }
      else v = this.text(n + '.json') || 'null';
      this.mem.set(n, { v, r: this.meta('rev:' + n) || '0' }); }
    return this.mem.get(n); }
  touch(names) { const r = Date.now().toString(36) + rand(2); for (const n of names) { this.meta('rev:' + n, r); this.mem.delete(n); } }
  ring() { for (const w of this.ctx.getWebSockets()) try { w.send('c'); } catch (e) {} }   // 열려 있는 화면에 '바뀌었다'고만 알린다. 자료는 화면이 자기 암호로 다시 받는다
  blocked(ip, add = 0) { const t = Date.now(), L = (this.miss.get(ip) || []).filter(x => t - x < 600000); for (let i = 0; i < add; i++) L.push(t); L.length ? this.miss.set(ip, L.slice(-400)) : this.miss.delete(ip); return L.length > 300; }   // 학교는 모두 같은 바깥 주소를 쓰므로 넉넉하게
  gate(pw, ip) { if (this.blocked(ip)) return BLOCK; if (this.conf.admin && pw === this.conf.admin) return ''; this.blocked(ip, 1); return '행정실 암호가 맞지 않습니다'; }

  async fetch(req) {
    const u = new URL(req.url), p = u.pathname, ip = ipOf(req), c = this.conf;
    if (p === '/plan.js') { const cur = c.admin ? `window.PC=${JSON.stringify({ name: c.name, id: c.id, cloud: true })};window.PLAN=${this.text('plan.json') || await this.sample(u)};`.replace(/</g, '\\u003c') : 'location.replace("/manage");'; return new Response(cur, { headers: { 'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'no-store' } }); }
    if (p === '/api/live') { if (req.headers.get('upgrade') !== 'websocket') return fail(426, 'websocket'); const [a, b] = Object.values(new WebSocketPair()); this.ctx.acceptWebSocket(b); return new Response(null, { status: 101, webSocket: a }); }
    if (p === '/api/ping') return json({ name: c.name || '', outside: true, dev: '', ip: '' });
    if (p.startsWith('/api/pc/')) return this.pc(req, p.slice(8), u, ip);
    if (this.blocked(ip)) return fail(429, BLOCK);
    if (p.startsWith('/db/')) return this.db(req, p.slice(4).replace(/\.json$/, ''), u, ip);
    if (p === '/api/watch' && req.method === 'POST') { let q; try { q = await req.json(); } catch (e) {} if (!Array.isArray(q?.p) || q.p.length > 8) return fail(400, '잘못된 요청');
      const ch = []; q.p.forEach(([path, rev], i) => { const x = this.read(String(path), false, ip); if (x.r !== rev) ch.push(`[${i},${JSON.stringify(x.r)},${x.v}]`); }); return json(`{"ch":[${ch.join(',')}]}`); }
    if (p === '/api/file' || p.startsWith('/api/file/')) return this.file(req, p.slice(10), ip);
    return fail(404, '없는 자리');
  }
  async sample(u) { return (await this.env.ASSETS.fetch(new URL('/sample-plan.json', u))).text(); }

  // 읽기: 없는 자리와 틀린 암호는 똑같이 null
  read(path, shallow, ip) {
    const p = path.split('/'), c = this.conf, nil = { v: 'null', r: 'x' }, bad = () => { this.blocked(ip, 1); return nil; };
    if (path === 'open') return this.live('open');
    if (p[0] === 'photo' && p.length === 2 && ID.test(p[1])) return { v: this.text(`photo/${hex(p[1])}.json`) || 'null', r: 'x' };
    if (p[0] === 'sec' && p.length === 2) return p[1] === c.admin && c.admin ? this.live('sec') : p[1] === c.teacher ? nil : bad();
    if ((p[0] === 'pub' || p[0] === 'tw') && p.length === 2) return p[1] === c.teacher && c.teacher ? this.live(p[0]) : p[1] === c.admin ? nil : bad();
    if (p[0] === 'req' && (p.length === 2 || p.length === 3)) { if (!c.teacher || p[1] !== c.teacher) return p[1] === c.admin ? nil : bad(); return p.length === 2 ? this.live('req') : ID.test(p[2]) ? { v: this.text('req/' + p[2]) || 'null', r: 'x' } : nil; }
    if (p[0] === 'bak' && (p.length === 2 || p.length === 3)) { if (!c.admin || p[1] !== c.admin) return bad(); if (p.length === 3) return ID.test(p[2]) ? { v: this.text(`bak/${hex(p[2])}.json`) || 'null', r: 'x' } : nil;
      const k = this.keys('bak/').map(x => unhex(x.slice(4, -5))); return { v: k.length ? JSON.stringify(Object.fromEntries(k.map(x => [x, true]))) : 'null', r: 'x' }; }
    return nil;
  }
  async db(req, path, u, ip) {
    if (req.method === 'GET') return json(this.read(path, u.searchParams.has('shallow'), ip).v);
    if (req.method !== 'PATCH' || path) return fail(405, '쓸 수 없는 자리');
    let b; try { b = await req.json(); } catch (e) {} if (!b || typeof b !== 'object') return fail(400, '읽을 수 없는 자료');
    const c = this.conf, admin = !!c.admin && 'gate/' + c.admin in b, teacher = !!c.teacher && 'gate/' + c.teacher in b, deny = () => { this.blocked(ip, 1); return fail(401, '암호가 맞지 않음'); };
    if (!admin && !teacher) return deny();
    const ws = [], hit = new Set();
    for (const [k, v] of Object.entries(b)) { const p = k.split('/'), n = p.length, del = v === null; if (p[0] === 'gate' || k === 'baechi') continue; let ok = false, key;
      if (k === 'open') { ok = admin && !del; key = 'open.json'; hit.add('open'); }
      else if (p[0] === 'sec' && n === 2) { ok = admin && p[1] === c.admin && !del; key = 'sec.json'; hit.add('sec'); }
      else if (p[0] === 'pub' && n === 2) { ok = admin && p[1] === c.teacher && !del; key = 'pub.json'; hit.add('pub'); }
      else if (p[0] === 'tw' && n === 2) { ok = p[1] === c.teacher && !del; key = 'tw.json'; hit.add('tw'); }
      else if (p[0] === 'req' && n === 3 && ID.test(p[2])) { ok = p[1] === c.teacher && (admin || !del); key = 'req/' + p[2]; hit.add('req'); }   // 지우기는 행정실만
      else if (p[0] === 'photo' && n === 2) { ok = ID.test(p[1]); key = `photo/${hex(p[1])}.json`; }
      else if (p[0] === 'bak' && n === 3) { ok = admin && p[1] === c.admin && ID.test(p[2]); key = `bak/${hex(p[2])}.json`; }
      else return fail(400, '쓸 수 없는 자리');
      if (!ok) return deny(); ws.push([key, del ? null : JSON.stringify(v)]); }
    this.ctx.storage.transactionSync(() => { for (const [k, v] of ws) v === null ? this.del(k) : this.put(k, v); this.touch(hit); });   // 모두 쓰거나 하나도 안 쓴다
    this.ring(); return json('{}');
  }
  // 하자보증서 PDF
  async file(req, id, ip) {
    if (req.method === 'GET') { const b = ID.test(id) && this.raw(`files/${hex(id)}.pdf`); if (!b) return new Response('없는 파일입니다', { status: 404, headers: { 'content-type': 'text/plain; charset=utf-8' } });
      return new Response(b, { headers: { 'content-type': 'application/pdf', 'content-disposition': "inline; filename*=UTF-8''" + encodeURIComponent(this.text(`files/${hex(id)}.txt`) || '하자보증서.pdf'), 'x-content-type-options': 'nosniff', 'x-robots-tag': 'noindex', 'cache-control': 'private, max-age=3600' } }); }
    const no = this.gate(req.headers.get('x-pw') || '', ip); if (no) return fail(403, no);
    if (req.method === 'DELETE') { if (ID.test(id)) for (const x of ['pdf', 'txt']) this.del(`files/${hex(id)}.${x}`); return json({ ok: true }); }
    if (req.method !== 'POST') return fail(405, '쓸 수 없는 자리');
    const b = new Uint8Array(await req.arrayBuffer()); if (b.length > 20 * MB || dec.decode(b.slice(0, 5)) !== '%PDF-') return fail(400, '20MB까지의 PDF만 올릴 수 있습니다');
    let n = ''; try { n = decodeURIComponent(req.headers.get('x-name') || ''); } catch (e) {} n = n.replace(/[\\/:*?"<>|\r\n]/g, '_').slice(0, 120) || '하자보증서.pdf';
    id = rand(18); this.ctx.storage.transactionSync(() => { this.put(`files/${hex(id)}.pdf`, b); this.put(`files/${hex(id)}.txt`, n); }); return json({ id, n, sz: b.length });
  }

  // ── 관리 화면(/manage, /make) ──
  async pc(req, act, u, ip) {
    if (req.headers.get('x-pc') !== '1') return fail(403, '관리 화면에서만 할 수 있습니다');
    const c = this.conf, pw = req.headers.get('x-pw') || '';
    if (act === 'status' && !pw) return json({ cloud: true, setup: !!c.admin, name: c.name || '', keySet: !!this.env.SETUP_KEY, version: VERSION });
    if (this.blocked(ip)) return fail(429, BLOCK);
    if (!c.admin) {   // 처음: 설치 암호를 아는 사람만
      if (!this.env.SETUP_KEY) return fail(400, 'Cloudflare 설정에 설치 암호(SETUP_KEY)가 없습니다');
      if (pw !== this.env.SETUP_KEY) { this.blocked(ip, 1); return fail(403, '설치 암호가 맞지 않습니다. Cloudflare에서 설치할 때 SETUP_KEY 칸에 넣은 글자입니다'); }
      if (act === 'status') return json({ cloud: true, setup: false, version: VERSION });
      if (act === 'setup') { const q = await req.json(), n = String(q.name || '').trim(), e = checkPw(q.admin, q.teacher); if (!n || n.length > 40) return fail(400, '학교 이름을 넣어 주세요'); if (e) return fail(400, e); return this.save({ id: rand(5), name: n, admin: q.admin, teacher: q.teacher }); }
      if (act === 'put') { const k = u.searchParams.get('k') || ''; if (!KEEP.test(k)) return fail(400, '알 수 없는 자료'); const b = new Uint8Array(await req.arrayBuffer()); if (b.length > 25 * MB) return fail(413, '자료가 너무 큽니다');
        this.ctx.storage.transactionSync(() => { if (k === 'req.json') for (const [i, v] of Object.entries(JSON.parse(dec.decode(b)) || {})) { if (ID.test(i)) this.put('req/' + i, JSON.stringify(v)); } else { if (k.endsWith('.json')) JSON.parse(dec.decode(b)); this.put(k, b); } }); return json({ ok: true }); }
      if (act === 'adopt') { const q = await req.json(); if (!ID.test(q.Admin || '') || !ID.test(q.Teacher || '') || !this.has('sec.json')) return fail(400, '배치도 프로그램에서 내려받은 자료 묶음이 아닙니다'); this.touch(['open', 'sec', 'pub', 'tw', 'req']); return this.save({ id: q.ID || rand(5), name: String(q.Name || '학교').slice(0, 40), admin: q.Admin, teacher: q.Teacher }); }
      return fail(400, '먼저 설치를 마쳐 주세요');
    }
    const no = this.gate(pw, ip); if (no) return fail(403, no);
    if (act === 'status') return json({ cloud: true, setup: true, ready: this.has('sec.json'), version: VERSION, name: c.name, admin: c.admin, teacher: c.teacher, ownKey: hasKey(this.env), plan: this.planName(), snap: this.meta('snap') || '', bytes: this.sql.databaseSize, live: this.ctx.getWebSockets().length });
    if (act === 'init') return json({ admin: c.admin, teacher: c.teacher, tw: this.has('tw.json') });
    if (act === 'keys') return json({ config: { ID: c.id, Name: c.name, Admin: c.admin, Teacher: c.teacher }, keys: [...new Set([...this.sql.exec("SELECT DISTINCT k FROM doc WHERE k NOT LIKE 'req/%' AND k NOT LIKE 'snap/%'").toArray().map(x => x.k), 'req.json'])] });
    if (act === 'blob') { const k = u.searchParams.get('k') || '', b = k === 'req.json' ? this.live('req').v.replace(/^null$/, '{}') : KEEP.test(k) && this.raw(k); return b ? new Response(b, { headers: { 'content-type': 'application/octet-stream', 'cache-control': 'no-store' } }) : fail(404, '없는 자료'); }
    if (req.method !== 'POST') return fail(405, '쓸 수 없는 자리');
    if (act === 'rename') { const n = String((await req.json()).name || '').trim(); if (!n || n.length > 40) return fail(400, '학교 이름을 넣어 주세요'); return this.save({ ...c, name: n }); }
    if (act === 'password') { const q = await req.json(), e = checkPw(q.admin, q.teacher); if (e) return fail(400, e);
      const rec = JSON.parse(this.text('sec.json') || 'null'); if (rec?.s) { const s = JSON.parse(rec.s); s.tpw = q.teacher; rec.s = JSON.stringify(s); this.put('sec.json', JSON.stringify(rec)); }   // 본 자료 안에도 교원 암호가 적혀 있다
      this.touch(['sec', 'pub', 'tw', 'req']); return this.save({ ...c, admin: q.admin, teacher: q.teacher }); }
    if (act === 'plan') { const t = (await req.text()).replace(/^\uFEFF/, ''); if (t.length > 6 * MB) return fail(413, '도면 파일이 너무 큽니다'); const e = checkPlan(t); if (e) return fail(400, e);
      this.ctx.storage.transactionSync(() => { if (this.has('sec.json')) { for (const k of this.keys('snap/')) this.del(k); for (const k of ['plan', 'open', 'sec', 'pub']) { const b = this.raw(k + '.json'); if (b) this.put(`snap/${k}.json`, b); } this.meta('snap', JSON.stringify({ t: Date.now(), plan: this.planName() })); } this.put('plan.json', t); });
      return json({ ok: true }); }
    if (act === 'undo') { if (!this.meta('snap')) return fail(400, '되돌릴 도면이 없습니다'); const rec = JSON.parse(this.text('snap/sec.json')), s = JSON.parse(rec.s); s.tpw = c.teacher; rec.s = JSON.stringify(s);
      this.ctx.storage.transactionSync(() => { for (const k of ['open', 'pub']) { const b = this.raw(`snap/${k}.json`); if (b) this.put(k + '.json', b); } this.put('sec.json', JSON.stringify(rec)); const p = this.raw('snap/plan.json'); p ? this.put('plan.json', p) : this.del('plan.json'); for (const k of this.keys('snap/')) this.del(k); this.meta('snap', ''); this.touch(['open', 'sec', 'pub']); }); this.ring(); return json({ ok: true }); }
    return fail(404, '없는 자리');
  }
  planName() { try { return JSON.parse(this.text('plan.json')).name || '이름 없는 도면'; } catch (e) { return '예시 학교 도면'; } }
  save(c) { this.meta('conf', JSON.stringify(c)); this.conf = c; this.ring(); return json({ ok: true }); }
  webSocketMessage() {}
  webSocketClose(w, code) { try { w.close(code === 1005 || code === 1006 ? 1000 : code); } catch (e) {} }
}
function checkPw(a, b) { const ok = x => /^[A-Za-z0-9]{8,40}$/.test(x || ''); return !ok(a) || !ok(b) ? '암호는 영문·숫자 8자 이상이어야 합니다' : a.toLowerCase() === b.toLowerCase() ? '행정실 암호와 교원 암호는 서로 달라야 합니다' : ''; }
// 도면 파일이 화면을 깨뜨리지 않게 모양을 살핀다(PC 설치판 checkPlan과 같은 내용)
function checkPlan(t) {
  let p; try { p = JSON.parse(t); } catch (e) { return '도면 파일을 읽을 수 없습니다'; }
  if (p?.plan !== 1 || !Array.isArray(p.buildings) || !p.buildings.length) return '이 프로그램의 도면 파일이 아닙니다';
  const seen = new Set(), num = v => Number.isFinite(v); let first = false;
  for (const b of p.buildings) { if (!b?.name || !Array.isArray(b.floors) || !b.floors.length || b.site && (b.site.length !== 6 || !b.site.every(num))) return `건물 「${b?.name || ''}」의 이름·층·위치(site)가 잘못됐습니다`;
    for (const f of b.floors) { const at = b.name + ' ' + f.name, ids = new Set(), S = f.strips || [], R = f.rooms || []; if (!f.name || seen.has(at)) return at + ': 층 이름이 없거나 겹칩니다'; seen.add(at); first ||= f.name === '1층'; if (!S.length && !R.length) return at + ': 실이 없습니다';
      for (const s of S) { let last = 0; for (const r of s.rooms || []) { if (!num(r?.[0]) || typeof r[1] !== 'string' || r[0] <= last) return at + ': 띠(strips)의 칸 순서가 잘못됐습니다'; last = r[0]; } if (!(s.unit > 0 && s.depth > 0) || last !== s.n) return at + ': 띠(strips)의 칸 수가 맞지 않습니다'; }
      for (const [i, r] of R.entries()) { if (!r?.name || !(r.rect?.length === 4 && r.rect.every(num)) && !(r.pts?.length >= 3 && r.pts.every(q => q?.length === 2 && q.every(num)))) return `${at}: ${i + 1}번째 실의 이름이나 모양이 없습니다`; if (r.id && ids.has(r.id)) return `${at}: 실 번호 ${r.id}가 겹칩니다`; ids.add(r.id); } } }
  return first ? '' : "'1층'이 있는 건물이 없습니다";
}
