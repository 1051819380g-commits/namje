// 평면도 읽기 물음글과 답의 모양. relay/plan_llm.py(중계 서버)와 같은 내용이다(mkcloud.py가 만든다 — 여기서 고치지 말 것).
export const MODEL = 'claude-opus-5-6';
export const SCHEMA = {"type": "object", "additionalProperties": false, "required": ["rooms", "exits", "doors", "unsure"], "properties": {"rooms": {"type": "array", "items": {"type": "object", "additionalProperties": false, "required": ["name", "use", "pts"], "properties": {"name": {"type": "string"}, "use": {"type": "string", "enum": ["교실", "특별실", "관리", "지원", "화장실", "공용", "창고"]}, "pts": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}}}}, "exits": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}, "doors": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}, "unsure": {"type": "array", "items": {"type": "string"}}}};
export const ask = (floor, w, h) => `이 그림은 학교 건물 한 층(${floor || '층 이름 없음'})의 평면도입니다. 배치도 프로그램에 넣을 수 있게 실의 모양과 이름을 읽어 주세요. 그림 크기는 가로 ${w}, 세로 ${h}픽셀입니다.

모든 좌표는 이 그림의 픽셀 좌표 [x, y]입니다(왼쪽 위가 0, 0).

rooms: 바닥이 있는 모든 공간을 빠짐없이.
- pts는 벽 안쪽 모서리를 한 방향으로 돈 꼭짓점. 네모난 실은 4개, ㄱ자나 비스듬한 실은 필요한 만큼.
- 맞붙은 두 실은 같은 벽선을 쓰도록 좌표를 맞춥니다. 비스듬한 벽을 함께 쓰는 두 실은 그 벽의 같은 꼭짓점을 씁니다. 실끼리 겹치지 않게 합니다.
- name은 그림에 적힌 글자 그대로. 이름이 없는 계단은 "계단실", 복도는 "복도", 넓은 통로는 "홀". 용도를 알 수 없는 빈 공간은 "이름 없음".
- 복도·홀·현관·방풍실도 반드시 하나의 실로 넣습니다. 실에서 나온 사람이 계단이나 바깥문까지 걸어갈 수 있게, 복도와 홀이 양쪽 실·계단과 맞닿아야 합니다.
- 위아래로 뚫린 곳(X표, OPEN), 승강기, 파이프 공간, 발코니 바깥, 옥상은 넣지 않습니다.
- use: 교실(학급 교실), 특별실(과학실·도서실·강당 등), 관리(행정실·교무실·교장실 등), 지원(보건실·급식실·휴게실·기계실 등), 화장실, 공용(복도·홀·현관·계단), 창고.
exits: 건물 밖으로 바로 나가는 문의 가운데 점. 없으면 빈 목록.
doors: 문 표시(호 모양이나 벽이 끊긴 곳)가 분명한 실 출입문의 가운데 점. 잘 안 보이면 넣지 않습니다.
unsure: 글자나 경계가 흐려 사람이 확인해야 할 것을 짧은 한국어 문장으로. 없으면 빈 목록.`;
// 쓸 수 있는 실만 남긴다
export function tidy(o) {
  const pt = p => Array.isArray(p) && p.length === 2 && p.every(v => Number.isFinite(v) && v >= -50 && v <= 3000);
  o.rooms = o.rooms.filter(r => r.pts.length >= 3 && r.pts.every(pt)).slice(0, 300); for (const k of ['exits', 'doors']) o[k] = o[k].filter(pt).slice(0, 300);
  if (!o.rooms.length) throw new Error('no rooms'); return o;
}
