// 배치도 설치판(타교용)의 평면도 읽기를 맥미니로 넘겨 준다(사용자 요청 2026-12-29). 학교망에서는 맥미니 주소(ts.net)가 막혀 이 주소를 거친다.
// 초대 코드·하루 한도·API 키는 모두 맥미니(plan_llm.py)가 맡는다. 여기에는 아무 비밀도 없고, 그림도 남기지 않는다.
const UP = 'https://macmini.tail2940ce.ts.net/plan', MAX = 9000000;
const no = (s, m) => new Response(JSON.stringify({ error: m }), { status: s, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
export async function onRequestPost({ request }) {
  const code = request.headers.get('x-plan-code') || '';
  if (!/^[A-Za-z0-9-]{8,40}$/.test(code)) return no(403, '초대 코드가 맞지 않습니다');
  const b = await request.arrayBuffer(); if (!b.byteLength || b.byteLength > MAX) return no(413, '그림이 너무 큽니다');
  try {
    const r = await fetch(UP, { method: 'POST', body: b, headers: { 'content-type': 'application/json', 'x-plan-code': code, 'user-agent': 'school-baechi-relay' } });
    if (!/json/.test(r.headers.get('content-type') || '')) return no(502, '도면을 읽는 서버가 꺼져 있습니다. 관리자에게 알려 주세요');
    return new Response(r.body, { status: r.status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
  } catch (e) { return no(502, '도면을 읽는 서버에 닿지 못했습니다'); }
}
