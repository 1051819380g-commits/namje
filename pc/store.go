package main

// 학교 자료 저장: Firebase Realtime Database가 하던 일 가운데 배치도가 쓰는 것만 한다.
// 자리: open, sec/<행정실 암호>, pub·tw/<교원 암호>, req/<교원 암호>/<번호>, photo/<번호>, bak/<행정실 암호>/<이름>
// 파일에는 암호를 넣지 않는다(sec.json, pub.json … 이름 고정). 쓰기는 새 파일에 다 쓴 뒤 이름을 바꿔 끼운다(정전 때 반쪽 파일 방지).
import (
	"crypto/sha1"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"
)

type M = map[string]json.RawMessage

var (
	idOK   = regexp.MustCompile(`^[A-Za-z0-9_-]{1,80}$`)
	null   = json.RawMessage("null")
	errPw  = errors.New("암호가 맞지 않음")
	errKey = errors.New("쓸 수 없는 자리")
)

type Store struct {
	mu   sync.Mutex
	dir  string
	one  map[string]json.RawMessage // open sec pub tw
	req  M
	wake chan struct{} // 바뀌면 닫고 새로 만든다
}

func writeFile(p string, b []byte) error {
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		return err
	}
	t := p + ".tmp"
	f, err := os.Create(t)
	if err != nil {
		return err
	}
	_, err = f.Write(b)
	if e := f.Sync(); err == nil {
		err = e
	}
	if e := f.Close(); err == nil {
		err = e
	}
	if err != nil {
		os.Remove(t)
		return err
	}
	// 백신이 새 파일을 잠깐 붙들고 있으면 바꿔 끼우기가 실패할 수 있어 몇 번 다시 해 본다
	for i := 0; ; i++ {
		if err = os.Rename(t, p); err == nil || i == 10 {
			return err
		}
		time.Sleep(50 * time.Millisecond)
	}
}

func openStore(dir string) (*Store, error) {
	s := &Store{dir: dir, one: M{}, req: M{}, wake: make(chan struct{})}
	for _, k := range []string{"open", "sec", "pub", "tw"} {
		b, err := os.ReadFile(filepath.Join(dir, k+".json"))
		if errors.Is(err, os.ErrNotExist) {
			continue
		}
		if err != nil {
			return nil, err
		}
		if !json.Valid(b) {
			return nil, errors.New(k + ".json 파일이 깨졌습니다")
		}
		s.one[k] = b
	}
	b, err := os.ReadFile(filepath.Join(dir, "req.json"))
	if err == nil {
		err = json.Unmarshal(b, &s.req)
	} else if errors.Is(err, os.ErrNotExist) {
		err = nil
	}
	if s.req == nil {
		s.req = M{}
	}
	return s, err
}

// 파일 이름은 대소문자를 가리지 않는 Windows에서도 겹치지 않게 16진수로
func (s *Store) blob(kind, id string) string {
	return filepath.Join(s.dir, kind, hex.EncodeToString([]byte(id))+".json")
}
func readOr(p string) json.RawMessage {
	b, err := os.ReadFile(p)
	if err != nil || !json.Valid(b) {
		return null
	}
	return b
}

func (s *Store) reqAll() json.RawMessage {
	if len(s.req) == 0 {
		return null
	}
	b, _ := json.Marshal(s.req)
	return b
}

// get: 없는 자리와 틀린 암호는 똑같이 null(암호를 맞혔는지 알 수 없게). miss = 암호가 틀린 읽기
func (s *Store) get(path string, shallow bool, c Config) (v json.RawMessage, miss bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	p := strings.Split(strings.Trim(path, "/"), "/")
	or := func(r json.RawMessage) json.RawMessage {
		if r == nil {
			return null
		}
		return r
	}
	switch {
	case p[0] == "open" && len(p) == 1:
		return or(s.one["open"]), false
	case p[0] == "photo" && len(p) == 2 && idOK.MatchString(p[1]):
		return readOr(s.blob("photo", p[1])), false
	case p[0] == "sec" && len(p) == 2:
		if p[1] != c.Admin {
			return null, true
		}
		v = or(s.one["sec"])
	case (p[0] == "pub" || p[0] == "tw") && len(p) == 2:
		if p[1] != c.Teacher {
			return null, true
		}
		v = or(s.one[p[0]])
	case p[0] == "req" && len(p) >= 2 && len(p) <= 3:
		if p[1] != c.Teacher {
			return null, true
		}
		if len(p) == 2 {
			v = s.reqAll()
		} else {
			v = or(s.req[p[2]])
		}
	case p[0] == "bak" && len(p) >= 2 && len(p) <= 3:
		if p[1] != c.Admin {
			return null, true
		}
		if len(p) == 3 {
			if !idOK.MatchString(p[2]) {
				return null, false
			}
			return readOr(s.blob("bak", p[2])), false
		}
		keys := map[string]bool{}
		es, _ := os.ReadDir(filepath.Join(s.dir, "bak"))
		for _, e := range es {
			if b, err := hex.DecodeString(strings.TrimSuffix(e.Name(), ".json")); err == nil {
				keys[string(b)] = true
			}
		}
		if len(keys) == 0 {
			return null, false
		}
		b, _ := json.Marshal(keys)
		return b, false
	default:
		return null, false
	}
	return v, false
}

// patch: 여러 자리를 한꺼번에 쓴다. gate/<암호>가 있어야 하고, 하나라도 권한이 없으면 아무것도 쓰지 않는다(Firebase 규칙과 같은 권한).
func (s *Store) patch(body M, c Config) error {
	_, admin := body["gate/"+c.Admin]
	_, teacher := body["gate/"+c.Teacher]
	if c.Admin == "" || (!admin && !teacher) {
		return errPw
	}
	type w struct {
		p []string
		v json.RawMessage
	}
	var ws []w
	for k, v := range body {
		p := strings.Split(k, "/")
		if p[0] == "gate" || k == "baechi" {
			continue
		}
		del, ok := string(v) == "null", false
		switch {
		case k == "open":
			ok = admin && !del
		case p[0] == "sec" && len(p) == 2:
			ok = admin && p[1] == c.Admin && !del
		case p[0] == "pub" && len(p) == 2:
			ok = admin && p[1] == c.Teacher && !del
		case p[0] == "tw" && len(p) == 2:
			ok = p[1] == c.Teacher && !del
		case p[0] == "req" && len(p) == 3 && idOK.MatchString(p[2]):
			ok = p[1] == c.Teacher && (admin || !del) // 지우기는 행정실만
		case p[0] == "photo" && len(p) == 2:
			ok = idOK.MatchString(p[1])
		case p[0] == "bak" && len(p) == 3:
			ok = admin && p[1] == c.Admin && idOK.MatchString(p[2])
		default:
			return errKey
		}
		if !ok {
			return errPw
		}
		ws = append(ws, w{p, v})
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	next, reqCh := M{}, false
	for k, v := range s.req {
		next[k] = v
	}
	for _, x := range ws {
		if x.p[0] == "req" {
			reqCh = true
			if string(x.v) == "null" {
				delete(next, x.p[2])
			} else {
				next[x.p[2]] = x.v
			}
		}
	}
	// 보수요청을 먼저 쓴다(가장 잃으면 안 되는 것)
	if reqCh {
		b, _ := json.Marshal(next)
		if err := writeFile(filepath.Join(s.dir, "req.json"), b); err != nil {
			return err
		}
		s.req = next
	}
	for _, x := range ws {
		var err error
		switch x.p[0] {
		case "open", "sec", "pub", "tw":
			if err = writeFile(filepath.Join(s.dir, x.p[0]+".json"), x.v); err == nil {
				s.one[x.p[0]] = x.v
			}
		case "photo", "bak":
			f := s.blob(x.p[0], x.p[len(x.p)-1])
			if string(x.v) == "null" {
				if err = os.Remove(f); errors.Is(err, os.ErrNotExist) {
					err = nil
				}
			} else {
				err = writeFile(f, x.v)
			}
		}
		if err != nil {
			return err
		}
	}
	s.bump()
	return nil
}
func (s *Store) bump() { close(s.wake); s.wake = make(chan struct{}) }

func rev(b json.RawMessage) string { h := sha1.Sum(b); return hex.EncodeToString(h[:8]) }
