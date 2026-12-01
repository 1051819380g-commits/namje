# namje 저장소 안내 (Claude 세션용)

- 남제학원 실 배치도. 사용자(행정실 주무관)가 직접 쓰고 고쳐 달라고 한다. **한국어, 결론 먼저.**
- 구조·자료 자리·시험 방법은 `README.md`. 자료 자리 설명은 `index.html`의 `req/<교원 암호>` 주석 덩어리에도 있다.
- 고칠 때는 **통째로 다시 쓰지 말고 필요한 곳만** 고친다. 왜 그렇게 했는지 짧은 한국어 주석(사용자 요청 날짜)을 단다.
- 한 줄짜리 긴 문장 **중간에 `//` 주석을 넣지 말 것** — 뒤 코드가 주석이 된다(두 번 사고 남). 중간에는 `/* */`.
- 고친 뒤: 스크립트 문법 확인(`node --check`) → `python3 -I tests/run.py` → 커밋·푸시 → 1분 뒤 https://namje.pages.dev 에서 바뀐 글자가 보이는지 `curl`로 확인.
- 보수요청·일정은 `collectReqs`(올릴 때)·`push`의 합치기(`merge3`, 이미 올라간 것을 고칠 때 학교 자료의 지금 것과 칸별로 합침)·`attachReqs`(받을 때)·`lsJson`(기기 사본)이 맞물려 있다. 번호(`id`)는 만들 때 `newId()`로 붙인다. 이 셋을 건드리면 반드시 `tests/run.py`.
- 진짜 학교 자료(Firebase)에 시험으로 쓰지 말 것. 시험은 `tests/fakefb.py`.
- 알림 서버는 `functions/api/push.js`(Pages Functions, KV `PUSH`). 비밀 열쇠는 KV에 있다 — 저장소에 열쇠를 넣지 말 것.
