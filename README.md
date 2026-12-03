# 남제학원 실 배치도

주소: https://namje.pages.dev — 이 저장소 `main`에 올리면 Cloudflare Pages가 1분쯤 뒤 자동으로 배포한다.

## 파일
| 파일 | 하는 일 |
|---|---|
| `index.html` | 화면 전부(스타일·도면·기능). 한 파일로 둔다 |
| `functions/api/push.js` | 보수요청 알림 서버(Cloudflare Pages Functions). KV 묶음 이름 `PUSH` 필요 |
| `sw.js` | 알림을 띄우고, 누르면 배치도를 연다(화면 파일은 저장해 두지 않는다) |
| `manifest.webmanifest`, `icon-*.png`, `apple-touch-icon.png`, `favicon-32.png` | 홈 화면 앱 이름 '배치도'와 아이콘 |
| `tests/run.py`, `tests/fakefb.py` | 회귀 시험(가짜 학교 자료로 여러 기기 흉내) |

## index.html 안의 큰 덩어리(위에서 아래로)
1. **스타일** `<style>` — 맨 끝에 휴대폰(`pointer:coarse` · 960px 이하) 규칙
2. **화면 틀** `<body>` — 윗줄 단추, 탭, 도면, 정보 창, 대화창(`<dialog>`)들
3. **도면 자료** `mainFloor` … `defaults` — 기본 도면, `migrate`(예전 저장 자료를 새 모양으로, `s.v` 판 번호)
4. **그리기** `render` → `renderTabs` · `renderPlan`(`drawFloor`, 전체 배치 `poseSite`) · `renderPanel`(정보 창)
5. **사용일정** `scAdd` `scHtml` … / **보수요청** `reqAct` `reqDel` `reqRemove` `renderReqs` / **사진** `ph…` / **하자보증** `wk…`
6. **함께 쓰기(학교 자료)** `tryMain` `listenReq` `listenTw` `push` `applyRemote` `collectReqs` `attachReqs` — 위쪽 주석에 자료 자리 설명
7. **보관·정리** `maybeBackup`(매일) `yearArchive`(학년도) `purgeOldReqs`(5년) `wipeOldReqs`(한 번만)
8. **조작** 뒤로가기(`hPush`…), 확대·끌기, 단추 처리, 알림 켜기(`pushBtn`), CCTV(`cc…`), 엑셀(`exportCsv` `csvSave`)
9. **자체 점검** `selfCheck` — 열 때 도면 계산이 맞는지 `console.assert`

## 학교마다 다른 값 (타교용)
- **학교 설정** `SCHOOL` (index.html 스크립트 맨 위): 이름, 기기 저장 이름, Firebase 주소, 건물 탭 묶음, 숨길 부속 건물, 물품대장 건물 줄임말, 학년도 보관 시작, CCTV 프로그램 이름
- **남제 도면 자료** (`TF` 표시부터 `defaults0`까지): 도면, 건물 이름 상수, 출입구 `GATES`, 전체 배치 위치 `SITE`, 예전 저장 자료 옮기기 `migrate` — 다른 학교는 자기 도면 자료로 바꾼다
- `functions/api/push.js` 맨 위 `DB`·`SUBJ`, `manifest.webmanifest`의 이름, 아이콘 그림

## 권한
- 암호 없음: 공개 사본(`open`)만 봄 · 교원(`pub/<교원 암호>`): 보수요청·사용일정·메모·물품(·켜 두면 실 이름) · 행정실(`sec/<행정실 암호>`): 전부
- `ro()` = 행정실이 아님, `noReq()` = 암호 없음. 화면 class: `body.ro`(암호 없음), `body.tch`(교원)

## 고친 뒤 확인
```
python3 - <<'X'   # 문법 확인
import re;s=open('index.html').read()
for i,m in enumerate(re.findall(r'<script>(.*?)</script>',s,re.S)): open(f'/tmp/s{i}.js','w').write(m)
X
for f in /tmp/s[0-9]*.js; do node --check $f; done
python3 -I tests/run.py   # 동기화 회귀 시험(진짜 학교 자료에는 접속하지 않음)
```
