package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"unsafe"
)

const canInstall = true

func hide(c *exec.Cmd) *exec.Cmd {
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	return c
}
func openBrowser(u string) { hide(exec.Command("rundll32", "url.dll,FileProtocolHandler", u)).Start() }
func alert(m string) {
	p, _ := syscall.UTF16PtrFromString(m)
	t, _ := syscall.UTF16PtrFromString("학교 배치도")
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(p)), uintptr(unsafe.Pointer(t)), 0x40)
}
func dataDir() string {
	b := os.Getenv("ProgramData")
	if b == "" {
		b = `C:\ProgramData`
	}
	return filepath.Join(b, "SchoolBaechi")
}
func programPath() string {
	b := os.Getenv("ProgramFiles")
	if b == "" {
		b = `C:\Program Files`
	}
	return filepath.Join(b, "SchoolBaechi", "SchoolBaechi.exe")
}

// 관리자 허락 창(UAC)을 띄워 이 프로그램을 설치 일로 다시 부른다. 실제 설치는 elevated()에서.
func askInstall(args ...string) error {
	self, _ := os.Executable()
	sh := syscall.NewLazyDLL("shell32.dll").NewProc("ShellExecuteW")
	u := func(s string) uintptr { p, _ := syscall.UTF16PtrFromString(s); return uintptr(unsafe.Pointer(p)) }
	var q []string
	for _, a := range args {
		q = append(q, `"`+a+`"`)
	}
	r, _, _ := sh.Call(0, u("runas"), u(self), u(strings.Join(q, " ")), 0, 1)
	if r <= 32 {
		return errStr("관리자 허락을 받지 못했습니다 (코드 " + strconv.Itoa(int(r)) + ")")
	}
	return nil
}
func currentUser() string { return os.Getenv("USERDOMAIN") + `\` + os.Getenv("USERNAME") }

// 관리자 권한으로 한 번만 하는 일: 프로그램 폴더에 복사, 방화벽 허용, 자동 켜기 등록, 켜기
func elevated(mode, user, port string, ready func()) error {
	run := func(n string, a ...string) error {
		if o, err := hide(exec.Command(n, a...)).CombinedOutput(); err != nil {
			return errStr(n + " " + a[0] + ": " + err.Error() + " " + strings.TrimSpace(string(o)))
		}
		return nil
	}
	exe, dir := programPath(), dataDir()
	self, _ := os.Executable()
	if !strings.EqualFold(self, exe) {
		b, err := os.ReadFile(self)
		if err != nil {
			return err
		}
		if err = retry(func() error { return writeFile(exe, b) }); err != nil {
			return err
		}
	}
	// 자료 폴더: 관리자·시스템·설치한 사람(또는 서비스 계정)만 읽는다. 암호가 든 설정 파일이 있어서.
	os.MkdirAll(dir, 0o755)
	if err := run("icacls", dir, "/inheritance:r", "/grant:r", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-19:(OI)(CI)M", user+":(OI)(CI)M"); err != nil {
		return err
	}
	hide(exec.Command("netsh", "advfirewall", "firewall", "delete", "rule", "name=SchoolBaechi")).Run()
	if err := run("netsh", "advfirewall", "firewall", "add", "rule", "name=SchoolBaechi", "dir=in", "action=allow", "protocol=TCP", "localport="+port, "program="+exe, "profile=any"); err != nil {
		return err
	}
	x := filepath.Join(filepath.Dir(exe), "task.xml")
	if err := writeFile(x, taskXML(mode, user, exe)); err != nil {
		return err
	}
	if err := run("schtasks", "/create", "/tn", "SchoolBaechi", "/xml", x, "/f"); err != nil {
		return err
	}
	ready()
	return run("schtasks", "/run", "/tn", "SchoolBaechi")
}
func elevatedRemove() error {
	hide(exec.Command("schtasks", "/end", "/tn", "SchoolBaechi")).Run()
	hide(exec.Command("schtasks", "/delete", "/tn", "SchoolBaechi", "/f")).Run()
	hide(exec.Command("netsh", "advfirewall", "firewall", "delete", "rule", "name=SchoolBaechi")).Run()
	return nil
}
