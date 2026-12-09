// 보수요청 알림(웹 푸시) — Cloudflare Pages Functions: https://namje.pages.dev/api/push
// 필요한 것: Pages 프로젝트에 KV 묶음(Binding) 이름 PUSH 하나. 비밀 열쇠(VAPID)는 처음 쓸 때 스스로 만들어 KV에 넣는다.
// GET  → { key }                       알림 구독에 쓰는 공개 열쇠
// POST { act:'sub',   pw, sub }        행정실 암호가 맞으면 이 기기를 받는 사람으로 적는다
// POST { act:'unsub', pw, endpoint }   이 기기를 뺀다
// POST { act:'test',  pw }             받는 사람 모두에게 시험 알림
// POST { act:'new',   tk, id }         새 보수요청 알림(학교 자료에 실제로 있고, 15분 안에 만든 것만, 한 번만)
const DB = 'https://cwnamhs-bcd-default-rtdb.firebaseio.com';   // ══ 학교 설정 ══ 그 학교 Firebase 주소(index.html의 SCHOOL.db와 같게)
const SUBJ = 'https://namje.pages.dev';   // 그 학교 배치도 주소
const enc = new TextEncoder();
const b64u = b => { let s = ''; for (const x of new Uint8Array(b)) s += String.fromCharCode(x); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
const unb64u = s => { s = s.replace(/-/g, '+').replace(/_/g, '/'); const t = atob(s + '='.repeat((4 - s.length % 4) % 4)); return Uint8Array.from(t, c => c.charCodeAt(0)); };
const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of a) { o.set(x, i); i += x.length; } return o; };
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
const KEYOK = /^[A-Za-z0-9_-]{1,80}$/;

async function hmac(key, data) { const k = await crypto.subtle.importKey('raw', key, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']); return new Uint8Array(await crypto.subtle.sign('HMAC', k, data)); }

async function vapid(env) {
  let v = await env.PUSH.get('vapid', 'json');
  if (!v) {
    const kp = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
    v = { jwk: await crypto.subtle.exportKey('jwk', kp.privateKey), pub: b64u(await crypto.subtle.exportKey('raw', kp.publicKey)) };
    await env.PUSH.put('vapid', JSON.stringify(v));
  }
  return v;
}

// RFC 8292: 보내는 쪽 확인표(JWT, ES256)
async function vapidAuth(v, endpoint) {
  const aud = new URL(endpoint).origin;
  const h = b64u(enc.encode(JSON.stringify({ typ: 'JWT', alg: 'ES256' })));
  const p = b64u(enc.encode(JSON.stringify({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: SUBJ })));
  const key = await crypto.subtle.importKey('jwk', v.jwk, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key, enc.encode(h + '.' + p));
  return `vapid t=${h}.${p}.${b64u(sig)}, k=${v.pub}`;
}

// RFC 8291: 받는 기기만 풀 수 있게 내용을 감싼다(aes128gcm)
async function encrypt(sub, text) {
  const ua = unb64u(sub.keys.p256dh), auth = unb64u(sub.keys.auth);
  const kp = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const as = new Uint8Array(await crypto.subtle.exportKey('raw', kp.publicKey));
  const uaKey = await crypto.subtle.importKey('raw', ua, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const secret = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: uaKey }, kp.privateKey, 256));
  const ikm = await hmac(await hmac(auth, secret), cat(enc.encode('WebPush: info\0'), ua, as, new Uint8Array([1])));
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const prk = await hmac(salt, ikm);
  const cek = (await hmac(prk, cat(enc.encode('Content-Encoding: aes128gcm\0'), new Uint8Array([1])))).slice(0, 16);
  const nonce = (await hmac(prk, cat(enc.encode('Content-Encoding: nonce\0'), new Uint8Array([1])))).slice(0, 12);
  const k = await crypto.subtle.importKey('raw', cek, 'AES-GCM', false, ['encrypt']);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: nonce }, k, cat(enc.encode(text), new Uint8Array([2]))));
  const head = new Uint8Array(21); head.set(salt); new DataView(head.buffer).setUint32(16, 4096); head[20] = 65;
  return cat(head, as, ct);
}

async function sendOne(env, v, sub, msg) {
  const body = await encrypt(sub, JSON.stringify(msg));
  const r = await fetch(sub.endpoint, { method: 'POST', body, headers: { Authorization: await vapidAuth(v, sub.endpoint), 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', TTL: '86400', Urgency: 'high' } });
  return r.status;
}

async function sendAll(env, msg) {
  const v = await vapid(env), list = await env.PUSH.list({ prefix: 'sub:' });
  let ok = 0, gone = 0, fail = 0;
  await Promise.all(list.keys.map(async ({ name }) => {
    const s = await env.PUSH.get(name, 'json'); if (!s) return;
    try { const st = await sendOne(env, v, s.sub, msg); if (st >= 200 && st < 300) ok++; else if (st === 404 || st === 410) { gone++; await env.PUSH.delete(name); } else fail++; }
    catch { fail++; }
  }));
  return { ok, gone, fail, n: list.keys.length };
}

const isAdmin = async pw => { if (!KEYOK.test(pw || '')) return false; const r = await fetch(`${DB}/sec/${pw}.json?shallow=true`); return r.ok && (await r.json().catch(() => null)) != null; };   // r.ok: 규칙이 읽기를 막으면 오류 글({error})이 와서 행정실로 잘못 볼 수 있어 막음(2026-12-09)
const subKey = async ep => 'sub:' + b64u(await crypto.subtle.digest('SHA-256', enc.encode(ep))).slice(0, 32);

export async function onRequestGet({ env }) {
  if (!env.PUSH) return json({ error: 'KV 묶음(PUSH)이 없습니다' }, 500);
  return json({ key: (await vapid(env)).pub });
}

export async function onRequestPost({ request, env }) {
  if (!env.PUSH) return json({ error: 'KV 묶음(PUSH)이 없습니다' }, 500);
  let b; try { b = await request.json(); } catch { return json({ error: 'bad json' }, 400); }
  if (b.act === 'sub' || b.act === 'unsub' || b.act === 'test') {
    if (!(await isAdmin(b.pw))) return json({ error: '행정실 암호가 아닙니다' }, 403);
    if (b.act === 'sub') {
      const s = b.sub; if (!s || !/^https:\/\//.test(s.endpoint || '') || !s.keys || !s.keys.p256dh || !s.keys.auth) return json({ error: 'bad sub' }, 400);
      await env.PUSH.put(await subKey(s.endpoint), JSON.stringify({ sub: { endpoint: s.endpoint, keys: { p256dh: s.keys.p256dh, auth: s.keys.auth } }, t: Date.now(), ua: (request.headers.get('user-agent') || '').slice(0, 160) }));
      return json({ ok: true });
    }
    if (b.act === 'unsub') { if (b.endpoint) await env.PUSH.delete(await subKey(b.endpoint)); return json({ ok: true }); }
    return json(await sendAll(env, { title: '🔔 시험 알림', body: '이 기기에서 보수요청 알림을 받습니다.', url: '/', tag: 'test' }));
  }
  if (b.act === 'new') {
    const { tk, id } = b; if (!KEYOK.test(tk || '') || !KEYOK.test(id || '')) return json({ error: 'bad' }, 400);
    const born = parseInt(id.slice(0, 8), 36); if (!(Math.abs(Date.now() - born) < 15 * 60e3)) return json({ skip: 'old' });
    if (await env.PUSH.get('seen:' + id)) return json({ skip: 'seen' });
    const n = await (await fetch(`${DB}/req/${tk}/${id}.json`)).json().catch(() => null);
    if (!n || n.sc || n.done || !n.t) return json({ skip: 'none' });
    await env.PUSH.put('seen:' + id, '1', { expirationTtl: 30 * 86400 });
    const where = [n.b, n.fl, n.rn].filter(Boolean).join(' ');
    return json(await sendAll(env, { title: '🚨 보수요청 · ' + (n.rn || where || '새 요청'), body: `${String(n.t).slice(0, 140)}${n.who ? ' — ' + n.who : ''}\n${where}`, url: '/?rq=' + id, tag: 'rq-' + id }));
  }
  return json({ error: 'act?' }, 400);
}
