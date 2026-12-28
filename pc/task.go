package main

import (
	"strings"
	"unicode/utf16"
)

// Windows 예약 작업(자동 켜기)
func taskXML(mode, user, exe string) []byte {
	esc := strings.NewReplacer("&", "&amp;", "<", "&lt;", ">", "&gt;").Replace
	trig, who := `<LogonTrigger><Enabled>true</Enabled><UserId>`+esc(user)+`</UserId></LogonTrigger>`, `<UserId>`+esc(user)+`</UserId><LogonType>InteractiveToken</LogonType>`
	if mode == "server" { // 로그인하지 않아도 켜지고, 권한이 가장 적은 서비스 계정으로 돈다
		trig, who = `<BootTrigger><Enabled>true</Enabled></BootTrigger>`, `<UserId>S-1-5-19</UserId>`
	}
	x := `<?xml version="1.0" encoding="UTF-16"?><Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"><Triggers>` + trig +
		`</Triggers><Principals><Principal id="A">` + who + `<RunLevel>LeastPrivilege</RunLevel></Principal></Principals><Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>` +
		`<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>` +
		`<ExecutionTimeLimit>PT0S</ExecutionTimeLimit><RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure></Settings><Actions Context="A"><Exec><Command>` + esc(exe) + `</Command><Arguments>--quiet</Arguments></Exec></Actions></Task>`
	out := []byte{0xff, 0xfe}
	for _, c := range utf16.Encode([]rune(x)) {
		out = append(out, byte(c), byte(c>>8))
	}
	return out
}
