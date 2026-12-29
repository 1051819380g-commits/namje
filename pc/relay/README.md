# 평면도 읽기 중계

설치판 `/make` 화면 → `https://namje.pages.dev/api/plan`(`pages_plan.js`, main의 `functions/api/plan.js`) → 맥미니 `/plan`(`plan_llm.py`) → Claude API.

- API 키는 맥미니에만 있다. 초대 코드(`plan_codes.json`)도 맥미니에만 두고 저장소에 넣지 않는다.
- 시험: `python3 test_plan_llm.py <llm.py가 있는 폴더>`(키·요금 안 씀), 화면은 `python3 -I ../tests/make.py <실행 파일>`.
- 설치판이 부르는 주소는 환경변수 `BAECHI_PLAN_URL`로 바꿀 수 있다.
