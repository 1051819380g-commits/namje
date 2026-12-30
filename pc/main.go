package main

// 학교 배치도 설치판: 파일 하나로 도는 작은 서버. 교직원은 이 PC 주소로 접속한다.
// 관리(설치·도면·암호·접속 시험)는 이 PC의 브라우저(http://localhost:포트/manage)에서만 된다.
import (
	"archive/zip"
	"bufio"
	"bytes"
	"crypto/rand"
	"crypto/sha256"
	"embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

const version = "0.3.1-시험"
const defPort = 8787
const planURL = "https://namje.pages.dev/api/plan" // 평면도 읽기 중계(relay/). 초대 코드가 있어야 한다

//go:embed web
var webFS embed.FS

type errStr string

func (e errStr) Error() string { return string(e) }

type Config struct {
	ID, Name, Admin, Teacher string
	Mode                     string // "" 아직 등록 안 함, office 업무 PC, server 늘 켜 둔 PC
	Port                     int
}
type Visit struct {
	T       int64  `json:"t"`
	IP      string `json:"ip"`
	Dev     string `json:"dev"`
	Outside bool   `json:"outside"`
}
type App struct {
	mu     sync.Mutex
	dir    string
	c      Config
	st     *Store
	visits []Visit
	miss   map[string][]int64
	tun    *exec.Cmd
	tunURL string
	tunMsg string
	tunLog []string
}

func (a *App) conf() Config { a.mu.Lock(); defer a.mu.Unlock(); return a.c }
func (a *App) saveConf(c Config) error {
	b, _ := json.MarshalIndent(c, "", " ")
	if err := writeFile(filepath.Join(a.dir, "config.json"), b); err != nil {
		return err
	}
	a.mu.Lock()
	a.c = c
	a.mu.Unlock()
	return nil
}

// ── 누가 부르는가 ──
func viaTunnel(r *http.Request) bool {
	return r.Header.Get("Cf-Connecting-Ip") != "" || r.Header.Get("X-Forwarded-For") != "" || r.Header.Get("Cf-Ray") != ""
}
func hostOnly(h string) string {
	if x, _, err := net.SplitHostPort(h); err == nil {
		return x
	}
	return h
}
func isLocal(r *http.Request) bool { // 터널로 온 요청도 이 PC에서 온 것처럼 보이므로 주소 이름과 머리글까지 본다
	h, ip := strings.ToLower(hostOnly(r.Host)), net.ParseIP(hostOnly(r.RemoteAddr))
	return ip != nil && ip.IsLoopback() && (h == "localhost" || h == "127.0.0.1") && !viaTunnel(r)
}
func clientIP(r *http.Request) string {
	ip := hostOnly(r.RemoteAddr)
	if p := net.ParseIP(ip); p != nil && p.IsLoopback() {
		if c := r.Header.Get("Cf-Connecting-Ip"); c != "" {
			return c
		}
	}
	return ip
}

// 암호 찍어 맞히기 막기: 한 곳에서 10분에 30번 넘게 틀리면 10분 쉬게 한다
func (a *App) blocked(ip string, add int) bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	now, keep := time.Now().Unix(), []int64{}
	for _, t := range a.miss[ip] {
		if now-t < 600 {
			keep = append(keep, t)
		}
	}
	for i := 0; i < add; i++ {
		keep = append(keep, now)
	}
	if len(keep) == 0 {
		delete(a.miss, ip)
	} else {
		a.miss[ip] = keep
	}
	return len(keep) > 30
}

func out(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(code)
	json.NewEncoder(w).Encode(v)
}
func fail(w http.ResponseWriter, code int, m string) { out(w, code, map[string]string{"error": m}) }

// ── 학교 자료 ──
func (a *App) db(w http.ResponseWriter, r *http.Request) {
	c, ip := a.conf(), clientIP(r)
	if a.blocked(ip, 0) {
		fail(w, 429, "암호를 여러 번 틀려 잠시 막혔습니다")
		return
	}
	p := strings.TrimSuffix(strings.TrimPrefix(r.URL.Path, "/db/"), ".json")
	switch r.Method {
	case "GET":
		v, miss := a.st.get(p, r.URL.Query().Has("shallow"), c)
		if miss && !strings.HasSuffix(p, "/"+c.Teacher) && !strings.HasSuffix(p, "/"+c.Admin) {
			a.blocked(ip, 1)
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		w.Write(v)
	case "PATCH":
		if p != "" {
			fail(w, 400, "쓸 수 없는 자리")
			return
		}
		var b M
		if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 60<<20)).Decode(&b); err != nil {
			fail(w, 400, "읽을 수 없는 자료")
			return
		}
		switch err := a.st.patch(b, c); {
		case errors.Is(err, errPw):
			a.blocked(ip, 1)
			fail(w, 401, err.Error())
		case errors.Is(err, errKey):
			fail(w, 400, err.Error())
		case err != nil:
			fail(w, 500, "저장하지 못했습니다: "+err.Error())
		default:
			w.Write([]byte("{}"))
		}
	default:
		w.WriteHeader(405)
	}
}
func (a *App) watch(w http.ResponseWriter, r *http.Request) {
	var q struct {
		Hold bool        `json:"hold"`
		P    [][2]string `json:"p"`
	}
	if json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<16)).Decode(&q) != nil || len(q.P) > 8 {
		fail(w, 400, "잘못된 요청")
		return
	}
	ip := clientIP(r)
	end := time.After(25 * time.Second)
	for n := 0; ; n++ {
		if a.blocked(ip, 0) {
			fail(w, 429, "암호를 여러 번 틀려 잠시 막혔습니다")
			return
		}
		c := a.conf()
		a.st.mu.Lock()
		wake := a.st.wake
		a.st.mu.Unlock()
		ch := [][3]any{}
		for i, x := range q.P {
			v, miss := a.st.get(x[0], false, c)
			if miss && n == 0 && !strings.HasSuffix(x[0], "/"+c.Teacher) && !strings.HasSuffix(x[0], "/"+c.Admin) {
				a.blocked(ip, 1)
			}
			if rv := rev(v); rv != x[1] {
				ch = append(ch, [3]any{i, rv, v})
			}
		}
		if len(ch) > 0 || !q.Hold {
			out(w, 200, map[string]any{"ch": ch})
			return
		}
		select {
		case <-wake:
		case <-end:
			out(w, 200, map[string]any{"ch": ch})
			return
		case <-r.Context().Done():
			return
		}
	}
}

// ── 하자보증서 PDF ──
func (a *App) file(w http.ResponseWriter, r *http.Request) {
	id := strings.Trim(strings.TrimPrefix(r.URL.Path, "/api/file"), "/")
	path := func(ext string) string { return filepath.Join(a.dir, "files", hex.EncodeToString([]byte(id))+ext) }
	if r.Method != "GET" {
		if ip := clientIP(r); a.blocked(ip, 0) || r.Header.Get("X-Pw") != a.conf().Admin || a.conf().Admin == "" {
			a.blocked(ip, 1)
			fail(w, 403, "행정실 암호가 맞지 않습니다")
			return
		}
	}
	switch r.Method {
	case "POST":
		b, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 20<<20))
		if err != nil || !bytes.HasPrefix(b, []byte("%PDF-")) {
			fail(w, 400, "20MB까지의 PDF만 올릴 수 있습니다")
			return
		}
		id = randID(18)
		n, _ := url.QueryUnescape(strings.ReplaceAll(r.Header.Get("X-Name"), "+", "%2B"))
		if n == "" {
			n = "하자보증서.pdf"
		}
		if err = writeFile(path(".pdf"), b); err == nil {
			err = writeFile(path(".txt"), []byte(n))
		}
		if err != nil {
			fail(w, 500, err.Error())
			return
		}
		out(w, 200, map[string]any{"id": id, "n": n, "sz": len(b)})
	case "GET":
		b, err := os.ReadFile(path(".pdf"))
		if !idOK.MatchString(id) || err != nil {
			http.Error(w, "없는 파일입니다", 404)
			return
		}
		n, _ := os.ReadFile(path(".txt"))
		w.Header().Set("Content-Type", "application/pdf")
		w.Header().Set("Content-Disposition", "inline; filename*=UTF-8''"+url.PathEscape(string(n)))
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Write(b)
	case "DELETE":
		if idOK.MatchString(id) {
			os.Remove(path(".pdf"))
			os.Remove(path(".txt"))
		}
		out(w, 200, map[string]bool{"ok": true})
	}
}
func randID(n int) string { b := make([]byte, n); rand.Read(b); return hex.EncodeToString(b) }

// ── 도면 파일 ──
func (a *App) plan() []byte {
	if b, err := os.ReadFile(filepath.Join(a.dir, "plan.json")); err == nil && json.Valid(b) {
		return b
	}
	b, _ := webFS.ReadFile("web/sample-plan.json")
	return b
}

// 도면 파일이 화면을 깨뜨리지 않게 모양을 살핀다
func checkPlan(b []byte) error {
	type strip struct {
		Unit, Depth float64
		N           int
		Rooms       [][2]any
	}
	var p struct {
		Plan      int
		Ground    [][2]any
		Buildings []struct {
			Name   string
			Site   []float64
			Doors  [][]any
			Floors []struct {
				Name   string
				Strips []strip
				Rooms  []struct {
					ID, Name string
					Rect     []float64
					Pts      [][2]float64
				}
			}
		}
	}
	if err := json.Unmarshal(b, &p); err != nil {
		return errStr("도면 파일을 읽을 수 없습니다: " + err.Error())
	}
	if p.Plan != 1 || len(p.Buildings) == 0 {
		return errStr("이 프로그램의 도면 파일이 아닙니다")
	}
	first, seen := false, map[string]bool{}
	for _, bd := range p.Buildings {
		if bd.Name == "" || len(bd.Floors) == 0 || (bd.Site != nil && len(bd.Site) != 6) {
			return errStr("건물 「" + bd.Name + "」의 이름·층·위치(site)가 잘못됐습니다")
		}
		for _, f := range bd.Floors {
			at, ids := bd.Name+" "+f.Name, map[string]bool{}
			if f.Name == "" || seen[at] {
				return errStr(at + ": 층 이름이 없거나 겹칩니다")
			}
			seen[at], first = true, first || f.Name == "1층"
			if len(f.Rooms) == 0 && len(f.Strips) == 0 {
				return errStr(at + ": 실이 없습니다")
			}
			for _, s := range f.Strips {
				last := 0.0
				for _, r := range s.Rooms {
					e, ok := r[0].(float64)
					_, ok2 := r[1].(string)
					if !ok || !ok2 || e <= last {
						return errStr(at + ": 띠(strips)의 칸 순서가 잘못됐습니다")
					}
					last = e
				}
				if s.Unit <= 0 || s.Depth <= 0 || int(last) != s.N {
					return errStr(at + ": 띠(strips)의 칸 수가 맞지 않습니다")
				}
			}
			for i, r := range f.Rooms {
				if r.Name == "" || (len(r.Rect) != 4 && len(r.Pts) < 3) {
					return errStr(fmt.Sprintf("%s: %d번째 실의 이름이나 모양이 없습니다", at, i+1))
				}
				if r.ID != "" && ids[r.ID] {
					return errStr(at + ": 실 번호 " + r.ID + "가 겹칩니다")
				}
				ids[r.ID] = true
			}
		}
	}
	if !first {
		return errStr("'1층'이 있는 건물이 없습니다")
	}
	return nil
}

// ── 묶어 내려받기·이어받기, 하루 백업 ──
var keepRe = regexp.MustCompile(`^(config|plan|open|sec|pub|tw|req)\.json$|^(photo|bak)/[0-9a-f]+\.json$|^files/[0-9a-f]+\.(pdf|txt)$`)

func (a *App) zipTo(w io.Writer, all bool) error {
	a.st.mu.Lock()
	defer a.st.mu.Unlock()
	z := zip.NewWriter(w)
	err := filepath.WalkDir(a.dir, func(p string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return nil
		}
		rel, _ := filepath.Rel(a.dir, p)
		rel = filepath.ToSlash(rel)
		if !keepRe.MatchString(rel) || (!all && (strings.HasPrefix(rel, "photo/") || strings.HasPrefix(rel, "files/"))) {
			return nil
		}
		b, err := os.ReadFile(p)
		if err != nil {
			return err
		}
		f, err := z.Create(rel)
		if err == nil {
			_, err = f.Write(b)
		}
		return err
	})
	if e := z.Close(); err == nil {
		err = e
	}
	return err
}
func (a *App) backup(name string) error {
	var b bytes.Buffer
	if err := a.zipTo(&b, false); err != nil {
		return err
	}
	d := filepath.Join(a.dir, "backups")
	if err := writeFile(filepath.Join(d, name+".zip"), b.Bytes()); err != nil {
		return err
	}
	es, _ := os.ReadDir(d)
	var days []string
	for _, e := range es {
		if regexp.MustCompile(`^\d{4}-\d\d-\d\d\.zip$`).MatchString(e.Name()) {
			days = append(days, e.Name())
		}
	}
	sort.Strings(days)
	for len(days) > 14 {
		os.Remove(filepath.Join(d, days[0]))
		days = days[1:]
	}
	return nil
}
func (a *App) importZip(b []byte) error {
	z, err := zip.NewReader(bytes.NewReader(b), int64(len(b)))
	if err != nil {
		return errStr("자료 묶음(zip)이 아닙니다")
	}
	files, total := map[string][]byte{}, int64(0)
	for _, f := range z.File {
		if !keepRe.MatchString(f.Name) {
			continue
		}
		r, err := f.Open()
		if err != nil {
			return err
		}
		x, err := io.ReadAll(io.LimitReader(r, 100<<20))
		r.Close()
		if err != nil {
			return err
		}
		if total += int64(len(x)); total > 4<<30 {
			return errStr("자료 묶음이 너무 큽니다")
		}
		files[f.Name] = x
	}
	var c Config
	if json.Unmarshal(files["config.json"], &c) != nil || !idOK.MatchString(c.Admin) || !idOK.MatchString(c.Teacher) || files["sec.json"] == nil {
		return errStr("배치도 프로그램에서 내려받은 자료 묶음이 아닙니다")
	}
	c.Mode, c.Port = "", a.conf().Port
	for n, x := range files {
		if n == "config.json" {
			continue
		}
		if err := writeFile(filepath.Join(a.dir, filepath.FromSlash(n)), x); err != nil {
			return err
		}
	}
	st, err := openStore(a.dir)
	if err != nil {
		return err
	}
	a.st.mu.Lock()
	a.st.one, a.st.req = st.one, st.req
	a.st.bump()
	a.st.mu.Unlock()
	return a.saveConf(c)
}

// ── 학교 밖 접속 시험(Cloudflare 임시 터널) ──
const cfVer = "2026.10.4"
const cfSum = "411b16d40c8d872243efeb52c550053d00af0a8a97fbb32e730fb8aba429eaa8"

func (a *App) setTun(m string) { a.mu.Lock(); a.tunMsg = m; a.mu.Unlock() }
func (a *App) tunnelStart() {
	a.mu.Lock()
	if a.tun != nil || strings.HasSuffix(a.tunMsg, "…") {
		a.mu.Unlock()
		return
	}
	a.tunMsg, a.tunURL, a.tunLog = "준비 중…", "", nil
	a.mu.Unlock()
	exe := os.Getenv("BAECHI_CLOUDFLARED")
	if exe == "" {
		exe = filepath.Join(a.dir, "cloudflared-"+cfVer+".exe")
		sum := func(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }
		if b, err := os.ReadFile(exe); err != nil || sum(b) != cfSum {
			a.setTun("Cloudflare 접속 도구를 내려받는 중… (55MB)")
			r, err := (&http.Client{Timeout: 10 * time.Minute}).Get("https://github.com/cloudflare/cloudflared/releases/download/" + cfVer + "/cloudflared-windows-amd64.exe")
			var b []byte
			if err == nil {
				if b, err = io.ReadAll(r.Body); err == nil && r.StatusCode != 200 {
					err = errStr("응답 " + strconv.Itoa(r.StatusCode))
				}
				r.Body.Close()
			}
			if err != nil {
				a.setTun("접속 도구를 내려받지 못했습니다(학교망이 github.com을 막았을 수 있습니다): " + err.Error())
				return
			}
			if sum(b) != cfSum {
				a.setTun("내려받은 접속 도구가 원본과 달라 쓰지 않았습니다")
				return
			}
			if err = writeFile(exe, b); err != nil {
				a.setTun("저장 실패: " + err.Error())
				return
			}
		}
	}
	cmd := hide(exec.Command(exe, "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:"+strconv.Itoa(a.conf().Port)))
	pipe, err := cmd.StderrPipe()
	if err == nil {
		err = cmd.Start()
	}
	if err != nil {
		a.setTun("접속 도구를 켜지 못했습니다(백신이 막았을 수 있습니다): " + err.Error())
		return
	}
	a.mu.Lock()
	a.tun, a.tunMsg = cmd, "주소를 받는 중…"
	a.mu.Unlock()
	re := regexp.MustCompile(`https://[a-z0-9-]+\.trycloudflare\.com`)
	sc := bufio.NewScanner(pipe)
	u := ""
	for sc.Scan() {
		l := sc.Text()
		a.mu.Lock()
		if a.tunLog = append(a.tunLog, l); len(a.tunLog) > 40 {
			a.tunLog = a.tunLog[1:]
		}
		if x := re.FindString(l); x != "" && !strings.Contains(x, "//api.") {
			u = x
			a.tunMsg = "주소는 받았고, 통로를 잇는 중…"
		}
		if strings.Contains(l, "Registered tunnel connection") {
			a.tunURL, a.tunMsg = u, "이어짐"
		}
		a.mu.Unlock()
	}
	cmd.Wait()
	a.mu.Lock()
	if a.tun == cmd {
		a.tun, a.tunURL = nil, ""
		if a.tunMsg != "껐음" {
			a.tunMsg = "통로가 끊겼습니다"
		}
	}
	a.mu.Unlock()
}
func (a *App) tunnelStop() {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.tunMsg, a.tunURL = "껐음", ""
	if a.tun != nil {
		a.tun.Process.Kill()
		a.tun = nil
	}
}

func myIPs() []string {
	var o []string
	ifs, _ := net.Interfaces()
	for _, i := range ifs {
		if i.Flags&net.FlagUp == 0 || i.Flags&net.FlagLoopback != 0 || regexp.MustCompile(`(?i)virtual|vethernet|vmware|docker|wsl|hyper-v`).MatchString(i.Name) {
			continue
		}
		as, _ := i.Addrs()
		for _, x := range as {
			if n, ok := x.(*net.IPNet); ok && n.IP.To4() != nil && !n.IP.IsLinkLocalUnicast() {
				o = append(o, n.IP.String())
			}
		}
	}
	// 바깥으로 나갈 때 쓰는 주소를 맨 앞에
	if c, err := net.Dial("udp", "203.0.113.1:9"); err == nil {
		m := c.LocalAddr().(*net.UDPAddr).IP.String()
		c.Close()
		sort.SliceStable(o, func(i, j int) bool { return o[i] == m && o[j] != m })
	}
	return o
}
func device(ua string) string {
	for _, x := range [][2]string{{"iPhone", "아이폰"}, {"iPad", "아이패드"}, {"Android", "안드로이드"}, {"Windows", "Windows PC"}, {"Macintosh", "맥"}, {"CrOS", "크롬북"}, {"Linux", "리눅스"}} {
		if strings.Contains(ua, x[0]) {
			return x[1]
		}
	}
	return "기타 기기"
}

// ── 관리(이 PC에서만) ──
func (a *App) pc(w http.ResponseWriter, r *http.Request) {
	if !isLocal(r) || r.Header.Get("X-Pc") != "1" { // 머리글을 요구해 다른 사이트가 몰래 부르지 못하게 한다
		fail(w, 403, "배치도를 설치한 PC에서만 할 수 있습니다")
		return
	}
	act, c := strings.TrimPrefix(r.URL.Path, "/api/pc/"), a.conf()
	if r.Method != "POST" && act != "status" && act != "init" && act != "netcheck" {
		w.WriteHeader(405)
		return
	}
	var q map[string]string
	if act == "setup" || act == "password" || act == "install" {
		json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<16)).Decode(&q)
	}
	bad := func(err error) bool {
		if err != nil {
			fail(w, 400, err.Error())
		}
		return err != nil
	}
	ok := func() { out(w, 200, map[string]bool{"ok": true}) }
	switch act {
	case "status":
		a.mu.Lock()
		o := map[string]any{"version": version, "name": c.Name, "admin": c.Admin, "teacher": c.Teacher, "mode": c.Mode, "port": c.Port, "canInstall": canInstall, "dir": a.dir,
			"ips": myIPs(), "visits": append([]Visit{}, a.visits...), "tun": map[string]any{"url": a.tunURL, "msg": a.tunMsg, "on": a.tun != nil, "log": a.tunLog}, "pid": os.Getpid()}
		a.mu.Unlock()
		a.st.mu.Lock()
		o["ready"] = a.st.one["sec"] != nil
		a.st.mu.Unlock()
		var p struct {
			Name string `json:"name"`
		}
		json.Unmarshal(a.plan(), &p)
		o["plan"] = p.Name
		out(w, 200, o)
	case "init":
		a.st.mu.Lock()
		tw := a.st.one["tw"] != nil
		a.st.mu.Unlock()
		out(w, 200, map[string]any{"admin": c.Admin, "teacher": c.Teacher, "tw": tw})
	case "setup":
		if c.Admin != "" {
			fail(w, 400, "이미 설치되어 있습니다")
			return
		}
		n := strings.TrimSpace(q["name"])
		if n == "" || len([]rune(n)) > 40 {
			fail(w, 400, "학교 이름을 넣어 주세요")
			return
		}
		if bad(checkPw(q["admin"], q["teacher"])) {
			return
		}
		c.ID, c.Name, c.Admin, c.Teacher = randID(5), n, q["admin"], q["teacher"]
		if bad(a.saveConf(c)) {
			return
		}
		ok()
	case "password":
		if bad(checkPw(q["admin"], q["teacher"])) || bad(a.backup("before-password")) {
			return
		}
		// 본 자료 안에도 교원 암호가 적혀 있어 같이 바꾼다
		a.st.mu.Lock()
		var rec struct {
			S string `json:"s"`
			T int64  `json:"t"`
		}
		var s M
		err := json.Unmarshal(a.st.one["sec"], &rec)
		if err == nil {
			err = json.Unmarshal([]byte(rec.S), &s)
		}
		if err == nil {
			s["tpw"], _ = json.Marshal(q["teacher"])
			b, _ := json.Marshal(s)
			rec.S = string(b)
			b, _ = json.Marshal(rec)
			if err = writeFile(filepath.Join(a.dir, "sec.json"), b); err == nil {
				a.st.one["sec"] = b
			}
		}
		a.st.mu.Unlock()
		if bad(err) {
			return
		}
		c.Admin, c.Teacher = q["admin"], q["teacher"]
		if bad(a.saveConf(c)) {
			return
		}
		a.st.mu.Lock()
		a.st.bump()
		a.st.mu.Unlock()
		ok()
	case "plan":
		b, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 10<<20))
		b = bytes.TrimPrefix(b, []byte("\xef\xbb\xbf"))
		if bad(err) || bad(checkPlan(b)) {
			return
		}
		if c.Admin != "" && bad(a.backup("before-plan-"+time.Now().Format("20060102-150405"))) {
			return
		}
		if bad(writeFile(filepath.Join(a.dir, "plan.json"), b)) {
			return
		}
		ok()
	case "read": // 평면도 한 층을 중계 서버로 보내고 읽은 결과를 그대로 돌려준다
		b, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 9<<20))
		if bad(err) {
			return
		}
		u := os.Getenv("BAECHI_PLAN_URL")
		if u == "" {
			u = planURL
		}
		q, _ := http.NewRequestWithContext(r.Context(), "POST", u, bytes.NewReader(b))
		q.Header.Set("Content-Type", "application/json")
		q.Header.Set("X-Plan-Code", r.Header.Get("X-Plan-Code"))
		res, err := (&http.Client{Timeout: 10 * time.Minute}).Do(q)
		if err != nil {
			fail(w, 502, "도면을 읽는 서버에 닿지 못했습니다. 인터넷이나 학교망 차단을 확인해 주세요")
			return
		}
		defer res.Body.Close()
		x, err := io.ReadAll(io.LimitReader(res.Body, 4<<20))
		if err != nil || !json.Valid(x) {
			fail(w, 502, "도면을 읽는 서버의 답을 받지 못했습니다. 다시 해 주세요")
			return
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		w.WriteHeader(res.StatusCode)
		w.Write(x)
	case "import":
		if c.Admin != "" {
			fail(w, 400, "이미 쓰고 있는 자료가 있어 이어받을 수 없습니다")
			return
		}
		b, err := io.ReadAll(http.MaxBytesReader(w, r.Body, 2<<30))
		if bad(err) || bad(a.importZip(b)) {
			return
		}
		ok()
	case "export":
		w.Header().Set("Content-Type", "application/zip")
		a.zipTo(w, true)
	case "netcheck":
		o := map[string]string{}
		var wg sync.WaitGroup
		var mu sync.Mutex
		for n, h := range map[string]string{"github": "github.com:443", "cf443": "api.trycloudflare.com:443", "t1": "region1.v2.argotunnel.com:7844", "t2": "region2.v2.argotunnel.com:7844"} {
			wg.Add(1)
			go func() {
				defer wg.Done()
				k, err := net.DialTimeout("tcp", h, 6*time.Second)
				v := "ok"
				if err != nil {
					v = err.Error()
				} else {
					k.Close()
				}
				mu.Lock()
				o[n] = v
				mu.Unlock()
			}()
		}
		wg.Wait()
		out(w, 200, o)
	case "tunnel-start":
		go a.tunnelStart()
		ok()
	case "tunnel-stop":
		a.tunnelStop()
		ok()
	case "install":
		m := q["mode"]
		if m != "office" && m != "server" {
			fail(w, 400, "설치 방식을 골라 주세요")
			return
		}
		res := filepath.Join(a.dir, "install-result.txt")
		os.Remove(res)
		if bad(askInstall("--install", m, currentUser(), strconv.Itoa(c.Port))) {
			return
		}
		for i := 0; i < 240; i++ {
			time.Sleep(500 * time.Millisecond)
			b, err := os.ReadFile(res)
			if err != nil || len(b) == 0 {
				continue
			}
			if string(b) != "ok" {
				fail(w, 400, string(b))
				return
			}
			c.Mode = m
			if bad(a.saveConf(c)) {
				return
			}
			ok()
			a.quitSoon()
			return
		}
		fail(w, 400, "설치가 끝나지 않았습니다. 관리자 허락 창을 확인해 주세요")
	case "uninstall":
		c.Mode = ""
		if bad(a.saveConf(c)) {
			return
		}
		ok()
		a.quitSoon()
	case "quit":
		ok()
		a.quitSoon()
	default:
		w.WriteHeader(404)
	}
}
func (a *App) quitSoon() {
	go func() { time.Sleep(700 * time.Millisecond); a.tunnelStop(); os.Exit(0) }()
}
func checkPw(x, y string) error {
	if !regexp.MustCompile(`^[A-Za-z0-9]{8,40}$`).MatchString(x) || !regexp.MustCompile(`^[A-Za-z0-9]{8,40}$`).MatchString(y) {
		return errStr("암호는 영문·숫자 8자 이상이어야 합니다")
	}
	if strings.EqualFold(x, y) {
		return errStr("행정실 암호와 교원 암호는 서로 달라야 합니다")
	}
	return nil
}
func retry(f func() error) (err error) {
	for i := 0; i < 20; i++ {
		if err = f(); err == nil {
			return
		}
		time.Sleep(500 * time.Millisecond)
	}
	return
}

func (a *App) page(name string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		b, err := webFS.ReadFile("web/" + name)
		if err != nil {
			http.NotFound(w, r)
			return
		}
		t := map[string]string{".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".png": "image/png", ".webmanifest": "application/manifest+json"}[filepath.Ext(name)]
		w.Header().Set("Content-Type", t)
		w.Header().Set("Cache-Control", "no-cache")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("X-Frame-Options", "SAMEORIGIN")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Write(b)
	}
}
func (a *App) routes() http.Handler {
	m := http.NewServeMux()
	m.HandleFunc("/db/", a.db)
	m.HandleFunc("/api/watch", a.watch)
	m.HandleFunc("/api/file", a.file)
	m.HandleFunc("/api/file/", a.file)
	m.HandleFunc("/api/pc/", a.pc)
	m.HandleFunc("/api/alive", func(w http.ResponseWriter, r *http.Request) {
		out(w, 200, map[string]string{"app": "school-baechi", "version": version})
	})
	m.HandleFunc("/api/ping", func(w http.ResponseWriter, r *http.Request) { // 접속 확인 쪽지
		if r.Method != "POST" {
			w.WriteHeader(405)
			return
		}
		v := Visit{time.Now().UnixMilli(), clientIP(r), device(r.UserAgent()), viaTunnel(r)}
		a.mu.Lock()
		if a.visits = append([]Visit{v}, a.visits...); len(a.visits) > 30 {
			a.visits = a.visits[:30]
		}
		n := a.c.Name
		a.mu.Unlock()
		out(w, 200, map[string]any{"name": n, "outside": v.Outside, "dev": v.Dev, "ip": v.IP})
	})
	m.HandleFunc("/plan.js", func(w http.ResponseWriter, r *http.Request) {
		c := a.conf()
		pc, _ := json.Marshal(map[string]any{"name": c.Name, "id": c.ID, "tunnel": viaTunnel(r)})
		w.Header().Set("Content-Type", "text/javascript; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		var p bytes.Buffer
		json.HTMLEscape(&p, a.plan())
		fmt.Fprintf(w, "window.PC=%s;window.PLAN=%s;", pc, p.Bytes())
	})
	pdf, _ := fs.Sub(webFS, "web")
	ph := http.FileServerFS(pdf)
	m.HandleFunc("/pdf/", func(w http.ResponseWriter, r *http.Request) { // PDF 읽는 도구(pdf.js) — 도면 만들기 화면만 쓴다
		if strings.HasSuffix(r.URL.Path, ".mjs") { // Windows 등록 정보에 따라 형식이 달라지지 않게 정해 준다
			w.Header().Set("Content-Type", "text/javascript; charset=utf-8")
		} else if strings.HasSuffix(r.URL.Path, ".wasm") {
			w.Header().Set("Content-Type", "application/wasm")
		}
		ph.ServeHTTP(w, r)
	})
	m.HandleFunc("/make", func(w http.ResponseWriter, r *http.Request) {
		if !isLocal(r) {
			http.Error(w, "도면 만들기는 배치도를 설치한 PC에서만 열립니다.", 403)
			return
		}
		a.page("make.html")(w, r)
	})
	m.HandleFunc("/manage", func(w http.ResponseWriter, r *http.Request) {
		if !isLocal(r) {
			http.Error(w, "관리 화면은 배치도를 설치한 PC에서만 열립니다.", 403)
			return
		}
		a.page("manage.html")(w, r)
	})
	m.HandleFunc("/check", a.page("check.html"))
	m.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/" {
			if regexp.MustCompile(`^/[a-z0-9-]+\.(png|js|webmanifest)$`).MatchString(r.URL.Path) {
				a.page(r.URL.Path[1:])(w, r)
			} else {
				http.NotFound(w, r)
			}
			return
		}
		if a.conf().Admin == "" {
			if isLocal(r) {
				http.Redirect(w, r, "/manage", 302)
			} else {
				a.page("check.html")(w, r)
			}
			return
		}
		a.page("index.html")(w, r)
	})
	return m
}

func ask(port int, method, path string) (string, error) {
	q, _ := http.NewRequest(method, fmt.Sprintf("http://localhost:%d%s", port, path), nil)
	q.Header.Set("X-Pc", "1")
	r, err := (&http.Client{Timeout: 3 * time.Second}).Do(q)
	if err != nil {
		return "", err
	}
	defer r.Body.Close()
	b, _ := io.ReadAll(r.Body)
	return string(b), nil
}

func main() {
	dir := dataDir()
	if dir == "" {
		dir = "data"
	}
	if len(os.Args) >= 5 && os.Args[1] == "--install" { // 관리자 권한으로 다시 불린 것
		p, _ := strconv.Atoi(os.Args[4])
		res := filepath.Join(dir, "install-result.txt")
		if err := elevated(os.Args[2], os.Args[3], strconv.Itoa(p), func() {
			writeFile(res, []byte("ok"))
			for i := 0; i < 60; i++ { // 지금 켜진 것이 꺼지기를 기다린다
				time.Sleep(500 * time.Millisecond)
				if _, err := ask(p, "GET", "/api/alive"); err != nil {
					return
				}
			}
		}); err != nil {
			writeFile(res, []byte(err.Error()))
			alert("설치하지 못했습니다.\n" + err.Error())
		}
		return
	}
	if len(os.Args) == 2 && os.Args[1] == "--remove" {
		elevatedRemove()
		return
	}
	quiet := len(os.Args) == 2 && os.Args[1] == "--quiet"
	if err := os.MkdirAll(dir, 0o755); err != nil {
		alert("자료 폴더를 만들지 못했습니다.\n" + err.Error())
		return
	}
	a := &App{dir: dir, miss: map[string][]int64{}}
	if b, err := os.ReadFile(filepath.Join(dir, "config.json")); err == nil {
		if err = json.Unmarshal(b, &a.c); err != nil {
			alert("설정 파일이 깨졌습니다.\n" + filepath.Join(dir, "config.json"))
			return
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		alert("설정 파일을 읽지 못했습니다.\n" + err.Error())
		return
	}
	if a.c.Port == 0 {
		a.c.Port = defPort
		if p, err := strconv.Atoi(os.Getenv("BAECHI_PORT")); err == nil {
			a.c.Port = p
		}
	}
	if quiet && a.c.Mode == "" {
		return
	}
	home := fmt.Sprintf("http://localhost:%d/manage", a.c.Port)
	if s, err := ask(a.c.Port, "GET", "/api/alive"); err == nil && strings.Contains(s, "school-baechi") {
		if quiet {
			return
		}
		if strings.Contains(s, `"`+version+`"`) { // 이미 켜져 있으면 관리 화면만 연다
			openBrowser(home)
			return
		}
		ask(a.c.Port, "POST", "/api/pc/quit") // 다른 판이 켜져 있으면 끄고 이 판으로
		time.Sleep(2 * time.Second)
	}
	var err error
	if a.st, err = openStore(dir); err != nil {
		alert("학교 자료를 읽지 못했습니다. 프로그램을 끄고 백업 폴더를 확인해 주세요.\n" + err.Error())
		return
	}
	var ln net.Listener
	if err = retry(func() (e error) { ln, e = net.Listen("tcp", ":"+strconv.Itoa(a.c.Port)); return }); err != nil {
		alert(fmt.Sprintf("%d번 포트를 다른 프로그램이 쓰고 있어 켜지 못했습니다.\n%v", a.c.Port, err))
		return
	}
	go func() {
		for {
			d := time.Now().Format("2006-01-02")
			if _, e := os.Stat(filepath.Join(dir, "backups", d+".zip")); e != nil && a.conf().Admin != "" {
				a.backup(d)
			}
			time.Sleep(30 * time.Minute)
		}
	}()
	if !quiet {
		openBrowser(home)
	}
	fmt.Println("켜짐", home, runtime.GOOS)
	s := &http.Server{Handler: a.routes(), ReadHeaderTimeout: 10 * time.Second, IdleTimeout: 60 * time.Second}
	s.Serve(ln)
}
