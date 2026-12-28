# 배치도 설치판 (다른 학교용)

파일 하나(`SchoolBaechi.exe`)로 도는 작은 서버. 학교 PC에서 켜면 교직원이 그 PC 주소로 접속한다. Firebase·Cloudflare 가입이 필요 없다.

- `mkweb.py` — 남제 `index.html`에서 남제 도면을 빼고 설치판 화면 `web/index.html`을 만든다. 남제에 새 기능이 생기면 main을 이 가지에 합치고 다시 돌린다.
- `store.go` 학교 자료(권한은 Firebase 규칙과 같다), `main.go` 화면·관리, `sys_windows.go`·`task.go` 설치(방화벽, 자동 켜기).
- `PLAN.md` 도면 파일 모양.
- 만들기: `python3 mkweb.py && GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags "-s -w -H windowsgui" -o SchoolBaechi.exe .`
- 시험: `go test . && go build -o /tmp/baechi . && python3 -I tests/e2e.py /tmp/baechi`
- 학교 자료: `C:\ProgramData\SchoolBaechi` (하루 백업은 그 안의 `backups`, 14일치)
