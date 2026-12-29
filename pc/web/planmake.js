// 평면도에서 읽은 것(층마다 그림 좌표) → 도면 파일(PLAN.md). 관리 화면의 '평면도로 도면 만들기'와 시험(tests/planmake.js)이 함께 쓴다.
// 읽은 것: { rooms: [{ name, use, pts: [[x, y], …] }], exits: [[x, y], …], doors: [[x, y], …] } — 단위는 그림 픽셀
const PlanMake = (() => {
  const D = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const area = P => P.reduce((a, p, i) => { const q = P[(i + 1) % P.length]; return a + p[0] * q[1] - q[0] * p[1]; }, 0) / 2;
  const cen = P => { const A = area(P); if (Math.abs(A) < 1e-9) return P[0]; let x = 0, y = 0; P.forEach((p, i) => { const q = P[(i + 1) % P.length], c = p[0] * q[1] - q[0] * p[1]; x += (p[0] + q[0]) * c; y += (p[1] + q[1]) * c; }); return [x / 6 / A, y / 6 / A]; };
  const box = P => { const x = P.map(p => p[0]), y = P.map(p => p[1]); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)]; };
  const isStair = r => /계단/.test(r.name);
  // 벽 두께만큼 벌어진 이웃 벽을 한 줄로: 비슷한 x(또는 y)끼리 묶어 평균으로 맞춘다. 맞닿은 벽이 있어야 문과 대피 동선이 이어진다
  function snap(rooms, tol) {
    for (const k of [0, 1]) {
      const v = rooms.flatMap(r => r.pts.map(p => p[k])).sort((a, b) => a - b), map = []; let g = [];
      const flush = () => { if (g.length) map.push([g[0], g.at(-1), g.reduce((a, b) => a + b, 0) / g.length]); g = []; };
      for (const x of v) { if (g.length && (x - g.at(-1) > tol || x - g[0] > tol * 1.8)) flush(); g.push(x); } flush();
      for (const r of rooms) for (const p of r.pts) p[k] = map.find(m => p[k] >= m[0] && p[k] <= m[1])[2];
    }
    for (const r of rooms) r.pts = r.pts.filter((p, i, P) => D(p, P[(i + 1) % P.length]) > 1e-6).filter((p, i, P) => { const a = P[(i - 1 + P.length) % P.length], b = P[(i + 1) % P.length]; return Math.abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) > 1e-6; });
    rooms = rooms.filter(r => r.pts.length >= 3 && Math.abs(area(r.pts)) > tol * tol);
    // 비스듬한 벽: 이웃 실의 비스듬한 벽과 거의 한 줄이면 그 줄 위로 꼭짓점을 옮긴다
    const slant = (a, b) => Math.min(Math.abs(a[0] - b[0]), Math.abs(a[1] - b[1])) > tol * 1.5;
    const walls = rooms.flatMap((r, i) => r.pts.map((p, j) => [i, p.slice(), r.pts[(j + 1) % r.pts.length].slice()])).filter(w => slant(w[1], w[2])).sort((a, b) => D(b[1], b[2]) - D(a[1], a[2]));
    rooms.forEach((r, i) => { const P = r.pts.map(p => p.slice()); P.forEach((p, j) => { const q = P[(j + 1) % P.length]; if (!slant(p, q)) return;
      for (const [k, a, b] of walls) { if (k === i || D(a, b) < D(p, q) * .999 || (D(a, b) < D(p, q) * 1.001 && k > i)) continue; const L = D(a, b), u = [(b[0] - a[0]) / L, (b[1] - a[1]) / L], off = c => (c[0] - a[0]) * u[1] - (c[1] - a[1]) * u[0], at = c => (c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1];
        if (Math.abs(off(p)) > tol * 2 || Math.abs(off(q)) > tol * 2 || Math.min(L, Math.max(at(p), at(q))) - Math.max(0, Math.min(at(p), at(q))) < tol * 2) continue;
        for (const c of [j, (j + 1) % P.length]) { const o = off(r.pts[c]); r.pts[c] = [r.pts[c][0] - o * u[1], r.pts[c][1] + o * u[0]]; } return; } }); });
    return rooms;
  }
  const near = (c, a, b) => { const L = D(a, b) ** 2 || 1, t = Math.max(0, Math.min(1, ((c[0] - a[0]) * (b[0] - a[0]) + (c[1] - a[1]) * (b[1] - a[1])) / L)); return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]; };
  // 층마다 그림 크기·위치가 달라도 겹치게: 같은 계단 두 개의 거리로 크기를, 가운데로 자리를 맞춘다. 계단이 모자라면 왼쪽 위에 맞춘다
  function fit(f, ref) {
    const S = q => q.rooms.filter(isStair).map(r => cen(r.pts)).sort((a, b) => a[0] - b[0] || a[1] - b[1]), a = S(f), b = S(ref);
    if (a.length >= 2 && b.length >= 2) { const k = D(b[0], b.at(-1)) / D(a[0], a.at(-1)); if (k > .3 && k < 3) return { k, dx: (b[0][0] + b.at(-1)[0]) / 2 - k * (a[0][0] + a.at(-1)[0]) / 2, dy: (b[0][1] + b.at(-1)[1]) / 2 - k * (a[0][1] + a.at(-1)[1]) / 2, by: '계단' }; }
    const A = box(f.rooms.flatMap(r => r.pts)), B = box(ref.rooms.flatMap(r => r.pts)); if (a.length && b.length) return { k: 1, dx: b[0][0] - a[0][0], dy: b[0][1] - a[0][1], by: '계단 하나' };
    return { k: 1, dx: B[0] - A[0], dy: B[1] - A[1], by: '왼쪽 위' };
  }
  const R = v => Math.round(v * 100) / 100 || 0;
  // bs = [{ name 건물, width 1층(없으면 맨 아래층) 가로 길이 m, floors: [{ name 층, read 읽은 것 }] }]
  function make(name, bs) {
    const note = [], buildings = []; let atX = 0, maxY = 0;
    for (const b of bs) {
      const fl = b.floors.map(f => { const q = JSON.parse(JSON.stringify(f.read)), B = box(q.rooms.flatMap(r => r.pts)), tol = Math.max(B[2] - B[0], B[3] - B[1]) * .009; return { name: f.name, rooms: snap(q.rooms, tol), exits: q.exits || [], doors: q.doors || [] }; });
      const ref = fl.find(f => f.name === '1층') || fl[0], B = box(ref.rooms.flatMap(r => r.pts)), m = b.width / (B[2] - B[0]);
      const floors = fl.map(f => { const t = f === ref ? { k: 1, dx: 0, dy: 0 } : fit(f, ref), to = p => [R((p[0] * t.k + t.dx - B[0]) * m), R((p[1] * t.k + t.dy - B[1]) * m)]; if (t.by && t.by !== '계단') note.push(`${b.name} ${f.name}: 계단 두 곳을 찾지 못해 ${t.by} 기준으로 겹쳤습니다`);
        const rooms = f.rooms.map((r, i) => ({ id: 'r' + i, name: r.name.trim() || '이름 없음', pts: r.pts.map(to), use: r.use }));
        const rdoors = f.doors.map(to).map(c => { let best = [.8]; for (const r of rooms) r.pts.forEach((p, i) => { const q = near(c, p, r.pts[(i + 1) % r.pts.length]), d = D(c, q); if (d < best[0]) best = [d, q]; }); return best[1]; }).filter(Boolean).map(q => ['', R(q[0]), R(q[1])]);
        return { name: f.name, rooms, exits: f.exits.map(to), ...(rdoors.length ? { rdoors } : {}) }; });
      const doors = [];   // 건물 출입구: 가장 가까운 바깥쪽 벽(공용 실 먼저)에 붙이고, 안쪽 방향을 잡는다
      for (const f of floors) { for (const c of f.exits) { let best = null; for (const r of f.rooms) { const s = Math.sign(area(r.pts)); r.pts.forEach((p, i) => { const e = r.pts[(i + 1) % r.pts.length], q = near(c, p, e), L = D(p, e), d = D(c, q) + (r.use === '공용' ? 0 : 1.5); if (!best || d < best.d) best = { d, q, n: [-(e[1] - p[1]) / L * s, (e[0] - p[0]) / L * s] }; }); }
        if (best && best.d < 6) doors.push(['', R(best.q[0]), R(best.q[1]), R(best.n[0]), R(best.n[1]), ...(f.name === '1층' ? [] : ['', f.name])]); } delete f.exits; }
      if (!doors.some(d => (d[6] || '1층') === '1층')) note.push(`${b.name}: 1층 바깥 출입문을 찾지 못했습니다`);
      const A = box(floors.flatMap(f => f.rooms.flatMap(r => r.pts)));
      buildings.push({ name: b.name, site: [1, 0, 0, 1, R(atX - A[0]), R(-A[1])], doors, floors }); atX += A[2] - A[0] + 20; maxY = Math.max(maxY, A[3] - A[1]);
    }
    const W = Math.max(40, atX - 20), H = Math.min(60, W * .6), y0 = maxY + 15; note.push('운동장과 교문은 건물 아래쪽에 임시로 두었습니다');
    return { plan: { plan: 1, name, groups: [{ k: 'hs', name: '건물', rest: true }], hide: [], ledger: {}, center: [R(W / 2), R((y0 + H) / 2)], ground: [['운동장', [[0, -R(y0)], [-R(W), -R(y0)], [-R(W), -R(y0 + H)], [0, -R(y0 + H)]]]], gates: [['정문', -R(W / 2), -R(y0 + H + 6), 1]], buildings }, note };
  }
  return { make, box, area, cen };
})();
if (typeof module !== 'undefined') module.exports = PlanMake;
