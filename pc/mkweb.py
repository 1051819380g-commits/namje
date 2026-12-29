# 남제 index.html → 설치판 화면(pc/web/index.html). 남제 도면 자료를 모두 빼고, 도면은 서버가 주는 /plan.js(window.PLAN)에서 읽는다.
# 남제에 새 기능이 생기면 main을 합친 뒤 이 파일만 다시 돌린다:  python3 pc/mkweb.py
import os, re
HERE = os.path.dirname(os.path.abspath(__file__))
s = open(os.path.join(HERE, '..', 'index.html'), encoding='utf-8').read()
def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (a[:80], s.count(a)); s = s.replace(a, b)
def cut(a, b, new):
    global s
    i = s.index(a); j = s.index(b, i); s = s[:i] + new + s[j:]
rep("<title>남제학원 실 배치도</title>", "<title>실 배치도</title>")
rep("<h1>남제학원 실 배치도</h1>", "<h1>실 배치도</h1>")
s = re.sub(r"\n  <!-- 도면 출처:.*?-->", "", s, count=1, flags=re.S)
# 서버가 주는 도면·학교 이름을 화면 코드보다 먼저 읽는다
i = s.index("<script>"); s = s[:i] + '<script src="/plan.js"></script>\n' + s[i:]
cut("// ══ 학교 설정 ══", "const KEY = SCHOOL.key;", r"""// ══ 학교 설정(설치판) ══ 학교 이름·도면은 설치한 프로그램이 /plan.js로 준다(window.PC, window.PLAN).
const PC = window.PC, PLAN = window.PLAN;
const SCHOOL = { name: PC.name, key: 'baechi-' + PC.id, db: '/db', groups: PLAN.groups || [{ k: 'hs', name: '건물', rest: true }], hide: PLAN.hide || [], ledger: PLAN.ledger || {}, since: new Date().getFullYear() - (new Date().getMonth() < 2 ? 1 : 0), ccProg: ['프로그램 1', '프로그램 2', '프로그램 3'] };
// 함께 쓰기: 원래 화면은 EventSource 3개로 바뀐 것을 받는다. http에서는 브라우저가 한 주소에 6개까지만 이어 줘 창을 둘만 열어도 막히므로,
// 설치판은 /api/watch 하나로 모아 묻는다(교내: 바뀔 때까지 25초 기다림, 밖에서 터널로 열 때와 창이 뒤로 갔을 때: 짧게 묻기).
const Live = { all: new Set(), busy: null, t: 0,
  // 구름판(학교 자기 Cloudflare): 웹소켓으로 '바뀌었다'는 신호만 받고 그때 묻는다. 웹소켓이 막힌 곳에서는 45초마다 묻는다(무료 요금제의 하루 요청 수 안에서)
  ws: null, beat: 0,
  sock() { const w = Live.ws; if (w && w.readyState < 2) return w.readyState === 1; if (document.hidden) return false;
    const n = Live.ws = new WebSocket(location.origin.replace(/^http/, 'ws') + '/api/live'); n.onopen = () => { clearInterval(Live.beat); Live.beat = setInterval(() => { if (n.readyState === 1) n.send('p'); }, 50000); Live.kick(); };
    n.onmessage = e => { if (e.data === 'c') setTimeout(Live.kick, Math.random() * 250); }; n.onclose = () => { if (Live.ws === n) { Live.ws = null; clearTimeout(Live.t); Live.t = setTimeout(Live.run, 5000 + Math.random() * 5000); } }; return false; },
  kick() { clearTimeout(Live.t); if (Live.busy) { Live.busy.abort(); Live.busy = null; } /* 비워 두어야 도중에 부른 것이 취소되지 않는다 */ Live.t = setTimeout(Live.run, 0); },
  async run() {
    if (!Live.all.size) return; const me = Live.busy = new AbortController(), asked = [...Live.all], hold = !PC.tunnel && !PC.cloud && !document.hidden; let wait = PC.cloud ? (Live.sock() ? 300000 : 45000) : hold ? 0 : document.hidden ? 15000 : 4000;
    try {
      const r = await fetch('/api/watch', { method: 'POST', signal: me.signal, body: JSON.stringify({ hold, p: asked.map(x => [x.path, x.rev]) }) }); if (!r.ok) throw new Error(r.status);
      for (const [i, rev, data] of (await r.json()).ch) { const x = asked[i]; if (!Live.all.has(x)) continue; x.rev = rev; x.up = true; x.emit('put', JSON.stringify({ path: '/', data })); }
    } catch (e) { if (me.signal.aborted) return; wait = 4000; for (const x of asked) if (Live.all.has(x) && x.onerror) x.onerror(e); }
    if (Live.busy !== me) return; Live.busy = null; clearTimeout(Live.t); Live.t = setTimeout(Live.run, wait);
  } };
class EventSource { constructor(u) { this.path = u.replace(/^\/db\//, '').replace(/\.json$/, ''); this.rev = ''; this.h = {}; Live.all.add(this); Live.kick(); }
  addEventListener(k, f) { (this.h[k] ||= []).push(f); } emit(k, data) { for (const f of this.h[k] || []) f({ type: k, data }); } close() { Live.all.delete(this); } }
document.addEventListener('visibilitychange', () => { if (!document.hidden) Live.kick(); });
""")
rep("// ── 도형: 좌표 단위는 m. 신관은 두 날개가 15° 기울어진 ∧ 모양 ──\n", "// ── 도형: 좌표 단위는 m ──\n")
rep("const rL = rot(-15), rR = rot(15);\n", "")
cut("// ══ 남제 도면 자료 ══", "// ── 상태 ──", r"""const TF = { '': p => p };
const rect = (x0, y0, x1, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
const shoelace = pts => Math.abs(pts.reduce((a, p, i) => { const q = pts[(i + 1) % pts.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2;
const info = (name, memo = '') => ({ name, use: guessUse(name), acs: [], acN: 0, memo, alias: '', area: '' });
function strip(tf, x0, unit, depth, n, list, memo) {
  const walls = [0], rooms = {}; let a = 0;
  for (const [end, name] of list) { rooms[a] = info(name, /계단/.test(name) ? '' : memo); walls.push(end); a = end; }
  return { tf, x0, unit, depth, n, walls, rooms };
}
const fx = (id, name, tf, pts) => ({ id, tf, pts, info: info(name) });
const mkRoom = (id, name, p, use, o = {}) => { const x = fx(id, name, '', p.length === 4 && !Array.isArray(p[0]) ? rect(...p) : p); Object.assign(x.info, { use, ...o }); x.info.acN = x.info.acs.length; return x; };
const acList = (n, t, y, m = '') => Array.from({ length: n }, () => ({ t, y, m }));
// ══ 도면 파일(PLAN)에서 읽는다 ══ 모양은 pc/PLAN.md. 건물마다 site(전체 배치 위치)·doors(출입구)·floors(층: strips 띠, rooms 실, fire 소방시설, rdoors 실 문)
const defaults0 = () => ({ v: 19, items: [], log: [], floors: PLAN.buildings.flatMap(b => b.floors.map(f => ({ bld: b.name, name: f.name,
  strips: (f.strips || []).map(q => strip('', q.x || 0, q.unit, q.depth, q.n, q.rooms, '')),
  fixed: (f.rooms || []).map((r, i) => mkRoom(r.id || 'r' + i, r.name, r.rect || r.pts, r.use || guessUse(r.name))) }))) });
const SITE = Object.fromEntries(PLAN.buildings.filter(b => b.site).map(b => [b.name, b.site]));
const SITE_C = PLAN.center || [0, 0];
const GROUND = PLAN.ground || [], GATES = PLAN.gates || [];
const DOORS = Object.fromEntries(PLAN.buildings.map(b => [b.name, b.doors || []]));
const doorsOf = f => f.dr ? f.dr.x.map(d => ['', ...d]) : (DOORS[f.bld] || []).filter(d => (d[6] || '1층') === f.name);
const ST = '계단실';
function migrate(s) {
  for (const f of s.floors) for (const i of [...(f.strips || []).flatMap(x => Object.values(x.rooms)), ...(f.fixed || []).map(x => x.info)]) {
    i.acs ||= Array.from({ length: +i.acN || 0 }, () => ({ t: i.acType || '', y: i.acYear || '', m: '' })); i.acN = i.acs.length; delete i.acType; delete i.acYear; }
  s.v = Math.max(+s.v || 0, 19); s.items ||= []; s.log ||= []; return s;
}
function defaults() { const s = defaults0(); for (const f of s.floors) for (const r of roomsOf(f)) r.info.memo = ''; return s; }

""")
cut("// 소방시설: 2024 배치도 엑셀", "// 소방시설 아이콘", """// 소방시설: 도면 파일의 floors[].fire = [[종류(소화전·펌프·탐지기·방화문), 틀, x, y, 설명], …]
const FIRE = Object.fromEntries(PLAN.buildings.map(b => [b.name, Object.fromEntries(b.floors.map(f => [f.name, f.fire || []]))]));
""")
i = s.index("const RDOORS = {"); i = s.rindex("\n// 실 출입문", 0, i) + 1; j = s.index("// 대피 동선: 실과", i)
s = s[:i] + """// 실 출입문: 도면 파일의 floors[].rdoors = [[틀, x, y], …]. 없으면 벽 가운데를 문으로 본다
const RDOORS = Object.fromEntries(PLAN.buildings.map(b => [b.name, Object.fromEntries(b.floors.map(f => [f.name, f.rdoors || []]))]));
// 화면에서 고친 층은 f.dr = { x: 건물 출입구, r: 실 문, n: 문이 없다고 표시한 어림 자리 }
const rdoorsOf = f => f.dr ? f.dr.r : ((RDOORS[f.bld] || {})[f.name] || []).map(([tf, x, y]) => TF[tf]([x, y]));
""" + s[j:]
for a, b in [('"(신관)(4층)인터넷강의실A"처럼', '"(본관)(2층)교무실"처럼'), ("// 기둥(신관 4m, 본관 9m 간격) — 도면다운 표시", "// 기둥 — 도면다운 표시"), ("(신관 지하 식당 등)", "(복도 없는 식당 등)"), ("(고등학교 본관 등)", "(길쭉한 건물 등)")]: rep(a, b)
# http 교내 주소에서도 되게
rep("location.protocol === 'https:') fetch('/api/file/'", "true) fetch('/api/file/'")
rep("if (location.protocol !== 'https:') throw new Error(", "if (false) throw new Error(")
rep("if (reqOk && tk && location.protocol === 'https:')", "if (false)")   # 휴대폰 알림은 설치판에 없다
rep("const pushOk = () => location.protocol === 'https:' && ", "const pushOk = () => false && ")
# 암호·알림 단추: 설치한 PC의 관리 화면에서 한다
cut("// 자체 점검: 벽을", "render(); autoZoom();", r"""for (const id of ['pushBtn', 'pushTest', 'tpwBtn']) $(id).style.display = 'none';
// 대피 동선 점검: 도면 파일을 넣을 때 관리 화면이 부른다
function evacReport(floors = state.floors) {
  const out = [];
  for (const f of floors) { let rs, e; try { rs = roomsOf(f); e = evacRoutes(f, rs); } catch (err) { out.push(`${f.bld} ${f.name}: 도면 오류 — ${err.message}`); continue; }
    if (!e) { out.push(`${f.bld} ${f.name}: 출입구(1층)나 계단이 없어 대피 동선을 그리지 못함`); continue; }
    const miss = rs.filter(r => r.info.use !== '공용' && !(e.dist[r.key] > 0)).map(r => r.info.name); if (miss.length) out.push(`${f.bld} ${f.name}: 대피 동선이 없는 실 — ${miss.join(', ')}`); }
  for (const b of new Set(floors.map(f => f.bld))) { if (!SITE[b]) out.push(`${b}: 전체 배치 위치(site)가 없음`); if (!floors.some(f => f.bld === b && doorsOf(f).length)) out.push(`${b}: 건물 출입구(doors)가 없음`); }
  if (!GROUND.some(([n]) => /운동장/.test(n))) out.push('전체 배치: 대피할 운동장이 없음'); else if (!siteEvac().length) out.push('전체 배치: 건물 밖 대피 동선이 없음');
  return out;
}
// 설치 마법사·도면 바꾸기: 관리 화면이 이 화면을 숨은 창(?pcinit)으로 열어, 도면 파일대로 첫 자료를 만든다. 암호는 설치한 PC에서만 받아 올 수 있다.
if (new URLSearchParams(location.search).has('pcinit')) (async () => {
  const say = m => parent.postMessage({ pcinit: 1, ...m }, location.origin);
  try {
    const c = await (await fetch('/api/pc/init', { headers: { 'x-pc': '1', 'x-pw': sessionStorage.getItem('pc-pw') || '' } })).json(); if (!c.admin) throw new Error('이 PC에서만 할 수 있습니다');
    state = defaults(); state.tpw = c.teacher; state.reqWiped = REQ_WIPE; const t = Date.now(), body = { ['sec/' + c.admin]: { s: mainJson(), t }, ['pub/' + c.teacher]: { s: pubJson(), t }, open: { s: openJson(), t }, ['gate/' + c.admin]: t };
    if (!c.tw) body['tw/' + c.teacher] = { s: JSON.stringify({ items: [], memo: {} }), t };
    /* 저장을 기다리는 사이 서버의 옛 자료가 화면에 들어오면 state가 바뀌므로 결과는 먼저 세어 둔다(2026-12-29) */
    const done = { ok: true, rooms: state.floors.reduce((a, f) => a + roomsOf(f).length, 0), floors: state.floors.length, warn: evacReport() };
    const r = await fetch('/db/.json', { method: 'PATCH', body: JSON.stringify(body) }); if (!r.ok) throw new Error('저장 실패 ' + r.status);
    say(done);
  } catch (e) { say({ ok: false, err: String(e.message || e) }); }
})();
""")
left = [l[:120] for l in s.split('\n') if re.search(r'남제|cwnamhs|신관|도서관동|namje', l)]
open(os.path.join(HERE, 'web', 'index.html'), 'w', encoding='utf-8').write(s)
print('만듦', len(s), '남은 남제 표현', left)
