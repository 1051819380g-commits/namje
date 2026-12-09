// 하자보증서 PDF 보관(사용자 요청 2026-12-04) — Cloudflare Pages Functions, 알림과 같은 KV 묶음 PUSH에 'pdf:<번호>'로 둔다(파일 하나 20MB까지).
// POST   /api/file        본문 = PDF 파일, 머리글 x-pw(행정실 암호) · x-name(파일 이름, encodeURIComponent) → { id, n, sz }
// GET    /api/file/<번호>  PDF를 브라우저에서 바로 보이게 돌려준다(번호는 맞히기 어려운 긴 값 — 사진과 같은 방식)
// DELETE /api/file/<번호>  머리글 x-pw(행정실 암호)
const DB = 'https://cwnamhs-bcd-default-rtdb.firebaseio.com';   // ══ 학교 설정 ══ index.html의 SCHOOL.db와 같게
const MAX = 20 * 1024 * 1024;
const KEYOK = /^[A-Za-z0-9_-]{1,80}$/;
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
const b64u = b => { let s = ''; for (const x of new Uint8Array(b)) s += String.fromCharCode(x); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
const isAdmin = async pw => { if (!KEYOK.test(pw || '')) return false; const r = await fetch(`${DB}/sec/${pw}.json?shallow=true`); return r.ok && (await r.json().catch(() => null)) != null; };   // r.ok: 규칙이 읽기를 막으면 오류 글({error})이 와서 행정실로 잘못 볼 수 있어 막음(2026-12-09)
const idOf = params => { const p = params && params.path; const id = Array.isArray(p) ? p[0] : p; return KEYOK.test(id || '') ? id : ''; };

export async function onRequestPost({ request, env }) {
  if (!env.PUSH) return json({ error: 'KV 묶음(PUSH)이 없습니다' }, 500);
  if (!(await isAdmin(request.headers.get('x-pw')))) return json({ error: '행정실 암호가 아닙니다' }, 403);
  const buf = await request.arrayBuffer();
  if (!buf.byteLength) return json({ error: '빈 파일입니다' }, 400);
  if (buf.byteLength > MAX) return json({ error: `파일이 너무 큽니다(20MB까지, 이 파일 ${(buf.byteLength / 1048576).toFixed(1)}MB)` }, 413);
  if (new TextDecoder().decode(new Uint8Array(buf, 0, 5)) !== '%PDF-') return json({ error: 'PDF 파일이 아닙니다' }, 415);
  let n = ''; try { n = decodeURIComponent(request.headers.get('x-name') || ''); } catch (e) {}
  n = n.replace(/[\\/:*?"<>|\r\n]/g, '_').slice(0, 120) || '하자보증서.pdf';
  const id = b64u(crypto.getRandomValues(new Uint8Array(18)));
  await env.PUSH.put('pdf:' + id, buf, { metadata: { n, sz: buf.byteLength, t: Date.now() } });
  return json({ id, n, sz: buf.byteLength });
}

export async function onRequestGet({ params, env }) {
  const id = idOf(params); if (!id || !env.PUSH) return new Response('없는 파일입니다', { status: 404 });
  const { value, metadata } = await env.PUSH.getWithMetadata('pdf:' + id, 'arrayBuffer');
  if (!value) return new Response('없는 파일입니다(지워졌을 수 있습니다)', { status: 404, headers: { 'content-type': 'text/plain; charset=utf-8' } });
  const n = (metadata && metadata.n) || '하자보증서.pdf';
  return new Response(value, { headers: { 'content-type': 'application/pdf', 'content-disposition': `inline; filename*=UTF-8''${encodeURIComponent(n)}`, 'cache-control': 'private, max-age=3600', 'x-content-type-options': 'nosniff', 'x-robots-tag': 'noindex' } });
}

export async function onRequestDelete({ request, params, env }) {
  const id = idOf(params); if (!id || !env.PUSH) return json({ error: 'bad' }, 400);
  if (!(await isAdmin(request.headers.get('x-pw')))) return json({ error: '행정실 암호가 아닙니다' }, 403);
  await env.PUSH.delete('pdf:' + id); return json({ ok: true });
}
