# 구름판 시험(내 PC 안의 Cloudflare 흉내 — wrangler dev).  python3 -I tests/cloud.py <wrangler가 깔린 node_modules> [그림 폴더]
import http.server, json, os, shutil, signal, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error
from playwright.sync_api import sync_playwright
for k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY', 'all_proxy'): os.environ.pop(k, None)
H = os.path.dirname(os.path.abspath(__file__)); shot = sys.argv[2] if len(sys.argv) > 2 else None; O = tempfile.mkdtemp(); bad = 0; got = {}
def ck(n, ok, x=''):
    global bad; bad += not ok; print('  ok ' if ok else '실패 ', n, '' if ok else x)
F = json.loads(subprocess.check_output(['node', '-e', 'console.log(JSON.stringify(require(process.argv[1])))', H + '/data/read5.js'])); W, HH = 1100, 520
class U(http.server.BaseHTTPRequestHandler):   # /ai = Claude API 흉내, 그 밖 = 중계 서버 흉내
    def log_message(s, *a): pass
    def do_POST(s):
        raw = s.rfile.read(int(s.headers['Content-Length'])) if s.headers.get('Content-Length') else b''.join(iter(lambda: s.rfile.read(int(s.rfile.readline(), 16) or 0) and s.rfile.readline() or b'', b''))
        b = json.loads(raw); ai = s.path == '/ai'; got['ai' if ai else 'relay'] = (dict(s.headers), b)
        if ai: t = b['messages'][0]['content'][1]['text']; n = t[t.index('한 층(') + 4:t.index(')의 평면도')]; w = int(t[t.index('가로 ') + 3:].split(',')[0])
        else: n, w = b['floor'], b['w']
        f = next(x['read'] for x in F if x['name'] == n); k = w / W; r = {'rooms': [{**r, 'pts': [[x * k, y * k] for x, y in r['pts']]} for r in f['rooms']], 'exits': [[x * k, y * k] for x, y in f.get('exits', [])], 'doors': [], 'unsure': []}
        o = {'stop_reason': 'end_turn', 'content': [{'type': 'thinking', 'thinking': ''}, {'type': 'text', 'text': json.dumps(r, ensure_ascii=False)}]} if ai else {'ok': r}
        o = json.dumps(o).encode(); s.send_response(200); s.send_header('Content-Type', 'application/json'); s.send_header('Content-Length', str(len(o))); s.end_headers(); s.wfile.write(o)
up = http.server.ThreadingHTTPServer(('127.0.0.1', 0), U); threading.Thread(target=up.serve_forever, daemon=True).start(); X = 'http://127.0.0.1:%d' % up.server_port
subprocess.check_call([sys.executable, H + '/../cloud/mkcloud.py', O]); os.symlink(os.path.abspath(sys.argv[1]), O + '/node_modules'); open(O + '/.dev.vars', 'w').write(f'SETUP_KEY=setup1234\nANTHROPIC_API_KEY=sk-test\nAI_URL={X}/ai\nPLAN_URL={X}/relay\n')
L = 'http://localhost:8791'; pr = None
def start():
    global pr; pr = subprocess.Popen(['node', O + '/node_modules/wrangler/bin/wrangler.js', 'dev', '--port', '8791', '--ip', '127.0.0.1', '--show-interactive-dev-session=false'], cwd=O, stdout=open(O + '/log', 'w'), stderr=subprocess.STDOUT, start_new_session=True, env={**os.environ, 'WRANGLER_SEND_METRICS': 'false', 'CI': '1'})
    for _ in range(60):
        time.sleep(.5)
        try: urllib.request.urlopen(L + '/api/ping'); return
        except urllib.error.HTTPError: return
        except OSError: pass
    print(open(O + '/log').read()[-1500:]); sys.exit(1)
def stop(): os.killpg(pr.pid, signal.SIGTERM); pr.wait()
def rq(m, u, b=None, h={}):
    try: r = urllib.request.urlopen(urllib.request.Request(L + u, b if b is None or isinstance(b, bytes) else json.dumps(b).encode(), {'x-pc': '1', **h}, method=m)); return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
start()
try:
    ck('설치 암호 없이 못 함', rq('POST', '/api/pc/setup', {'name': 'x', 'admin': 'ADMIN12345', 'teacher': 'TEACH12345'})[0] == 403)
    ck('설치 전에는 자료를 못 씀', rq('PATCH', '/db/.json', {'gate/undefined': 1, 'open': {'s': '1'}})[0] == 401 and rq('PATCH', '/db/.json', {'gate/': 1, 'open': {'s': '1'}})[0] == 401)
    with sync_playwright() as p:
        b = p.chromium.launch(args=['--no-proxy-server']); er = []; C = b.new_context(viewport={'width': 1200, 'height': 900}, accept_downloads=True); M = C.new_page(); M.on('pageerror', lambda e: er.append(str(e))); M.on('dialog', lambda x: x.accept())
        M.goto(L); M.wait_for_url('**/manage'); M.wait_for_selector('#login:not([hidden])'); M.fill('#lk', 'wrongkey'); M.press('#lk', 'Enter'); M.wait_for_selector('#lm.err')
        M.fill('#lk', 'setup1234'); M.press('#lk', 'Enter'); M.wait_for_selector('#setup:not([hidden])'); M.fill('#n', '구름초등학교'); M.fill('#pa', 'ADMIN12345'); M.fill('#pt', 'TEACH12345')
        if shot: M.screenshot(path=shot + '/c1.png')
        M.click('#start'); M.wait_for_function("/넣었/.test(document.querySelector('#plm').textContent)", timeout=40000); ck('첫 자료', True); ck('설치 암호는 한 번만', rq('GET', '/api/pc/status', h={'x-pw': 'setup1234'})[0] == 403)
        if shot: M.wait_for_timeout(300); M.screenshot(path=shot + '/c2.png', full_page=True)
        ck('암호 없는 사람', json.loads(rq('GET', '/api/pc/status')[1]).get('admin') is None and rq('GET', '/api/pc/keys', h={'x-pw': 'TEACH12345'})[0] == 403 and rq('GET', '/db/sec/WRONG.json')[1] == b'null')
        # 함께 쓰기: 교원 요청이 행정실 화면에 바로
        A = b.new_context().new_page(); T = b.new_context().new_page(); hits = []
        for g, w in ((A, 'ADMIN12345'), (T, 'TEACH12345')): g.on('pageerror', lambda e: er.append(str(e))); g.goto(L + '/#' + w); g.wait_for_function('!!role&&Live.ws&&Live.ws.readyState===1', timeout=15000)
        A.wait_for_timeout(1500); A.on('request', lambda r: hits.append(r.url)); A.wait_for_timeout(3000); ck('가만히 있으면 묻지 않음', not hits, hits)
        T.evaluate("cur=0;site=false;allView=false;sel=roomsOf(state.floors[0]).find(r=>r.info.use!=='공용').key;reqForm=cur+':'+sel;render()"); T.fill('#r-text', '형광등 교체'); T.click('[data-reqsave]'); t0 = time.time()
        A.wait_for_function("state.floors.some(f=>roomsOf(f).some(r=>(r.info.reqs||[]).some(q=>q.t==='형광등 교체')))", timeout=9000); print('      요청이 뜨기까지 %.1f초' % (time.time() - t0)); ck('보수요청 함께 보기', True)
        st, _ = rq('PATCH', '/db/.json', {'gate/TEACH12345': 1, 'open': {'s': '{}'}}); ck('교원은 도면을 못 바꿈', st == 401); rid = list(json.loads(rq('GET', '/db/req/TEACH12345.json')[1]))[0]; ck('교원은 요청을 못 지움', rq('PATCH', '/db/.json', {'gate/TEACH12345': 1, 'req/TEACH12345/' + rid: None})[0] == 401)
        big = 'data:' + 'x' * 3_400_000; ck('큰 사진(3.4MB)', rq('PATCH', '/db/.json', {'gate/TEACH12345': 1, 'photo/ph1': big})[0] == 200 and json.loads(rq('GET', '/db/photo/ph1.json')[1]) == big)
        pdf = b'%PDF-1.4' + os.urandom(5_000_000); s_, r_ = rq('POST', '/api/file', pdf, {'x-pw': 'ADMIN12345', 'x-name': '%EB%B3%B4%EC%A6%9D.pdf'}); fid = json.loads(r_)['id']; ck('하자보증서 PDF', s_ == 200 and rq('GET', '/api/file/' + fid)[1] == pdf and rq('POST', '/api/file', b'%PDF-', {'x-pw': 'TEACH12345'})[0] == 403)
        # 평면도로 만들기: 자기 API 키로
        M.click('#mkb'); M.wait_for_selector('.bn'); M.fill('.bw', '60'); M.wait_for_function('own===true'); ck('자기 키면 초대 코드 칸이 없음', M.is_hidden('#cl')); pics = []
        for x in F: fp = os.path.join(O, x['name'] + '.png'); n = b.new_page(viewport={'width': W, 'height': HH}); n.set_content('<h1>' + x['name']); n.screenshot(path=fp); n.close(); pics.append(fp)
        M.set_input_files('section [type=file]', pics); M.wait_for_function('B[0].floors.length===5')
        for i in range(5): M.click('.rd >> nth=%d' % i)
        M.wait_for_function("document.querySelectorAll('.st.good').length===5", timeout=30000); h_, b_ = got['ai']; ck('Claude로 바로 보냄', h_.get('x-api-key') == 'sk-test' and b_['messages'][0]['content'][0]['source']['data'].startswith('iVBOR') and b_['output_config']['format']['type'] == 'json_schema', list(h_))
        s_, r_ = rq('POST', '/api/pc/read', {'floor': '1층', 'w': 1100, 'h': 520, 'media': 'image/png', 'image': 'x' * 200}, {'x-pw': 'ADMIN12345', 'x-plan-code': 'NJ-TEST'}); ck('초대 코드로 중계', s_ == 200 and got['relay'][0].get('x-plan-code') == 'NJ-TEST', r_[:200]); ck('암호 없이 못 읽힘', rq('POST', '/api/pc/read', {'a': 1})[0] == 403)
        M.click('#apply'); M.wait_for_function("/5개 층/.test(document.querySelector('#plm')?.textContent)", timeout=40000); t = M.inner_text('#plm'); print('     ', t); ck('새 도면 83실·대피도', '83곳' in t and '모든 층' in t)
        A.reload(); A.wait_for_function("role==='admin'"); A.wait_for_timeout(700); n83 = "state.floors.reduce((a,f)=>a+roomsOf(f).length,0)"; ck('화면에 새 도면', A.evaluate(n83) == 83)
        # 문 고치기 → 다른 기기에 반영
        A.evaluate("applyRemote();cur=1;drOwn(state.floors[1]).r.push([1,1]);save()"); T.reload(); T.wait_for_function('!!role'); T.wait_for_timeout(1500); ck('고친 문이 교원 화면에', T.evaluate("state.floors[1].dr&&state.floors[1].dr.r.length") == 1)
        # 되돌리기, 암호 바꾸기, 내려받기 → 새로 설치해 이어받기
        M.reload(); M.wait_for_selector('#und:not([hidden])'); M.click('#und'); M.wait_for_function("/되돌렸/.test(document.querySelector('#plm').textContent)"); A.reload(); A.wait_for_function("role==='admin'"); A.wait_for_timeout(700); ck('도면 되돌리기', A.evaluate(n83) != 83)
        M.click('#pwb'); M.fill('#na', 'NEWADMIN11'); M.fill('#nt', 'NEWTEACH11'); M.click('#pws'); M.wait_for_selector('#pm.good'); ck('암호 바꾸기', rq('GET', '/db/sec/ADMIN12345.json')[1] == b'null' and b'NEWTEACH11' in rq('GET', '/db/sec/NEWADMIN11.json')[1] and rid.encode() in rq('GET', '/db/req/NEWTEACH11.json')[1])
        with M.expect_download() as dl: M.click('#exb')
        z = os.path.join(O, 'all.zip'); dl.value.save_as(z); import zipfile; Z = zipfile.ZipFile(z); ck('자료 묶음', Z.testzip() is None and {'config.json', 'sec.json', 'req.json', 'photo/%s.json' % b'ph1'.hex(), 'files/%s.pdf' % fid.encode().hex()} <= set(Z.namelist()), Z.namelist())
        stop(); start(); ck('껐다 켜도 자료가 남음', rid.encode() in rq('GET', '/db/req/NEWTEACH11.json')[1]); stop(); shutil.rmtree(O + '/.wrangler'); start()
        N = b.new_context().new_page(); N.on('pageerror', lambda e: er.append(str(e))); N.goto(L + '/manage'); N.fill('#lk', 'setup1234'); N.press('#lk', 'Enter'); N.wait_for_selector('#setup:not([hidden])'); N.click('summary'); N.set_input_files('#zf', z); N.wait_for_selector('#more:not([hidden])', timeout=30000)
        ck('새로 설치해 이어받기', rid.encode() in rq('GET', '/db/req/NEWTEACH11.json')[1] and json.loads(rq('GET', '/db/photo/ph1.json')[1]) == big and rq('GET', '/api/file/' + fid)[1] == pdf and '구름초등학교' in N.inner_text('#ttl'))
        ck('화면 오류 없음', not er, er[:3]); b.close()
    if os.environ.get('PC_EXE'):   # 구름판에서 받은 묶음을 PC 설치판이 이어받는가
        e = subprocess.Popen([os.environ['PC_EXE']], env={**os.environ, 'BAECHI_DATA': tempfile.mkdtemp(), 'BAECHI_PORT': '8792'}, stdout=subprocess.DEVNULL); time.sleep(1); L = 'http://localhost:8792'; s_, r_ = rq('POST', '/api/pc/import', open(z, 'rb').read()); ck('PC 설치판이 이어받음', s_ == 200 and rid.encode() in rq('GET', '/db/req/NEWTEACH11.json')[1] and rq('GET', '/api/file/' + fid)[1] == pdf, r_[:200]); e.terminate()
    for _ in range(310 if not bad else 0): rq('GET', '/db/sec/GUESS%d.json' % _) if L.endswith('8791') else None
finally:
    stop(); tail = open(O + '/log').read(); print('서버 오류:', [l for l in tail.split('\n') if 'Uncaught' in l or 'ERROR' in l][:3])
print('모두 통과' if not bad else '실패 %d' % bad); sys.exit(bool(bad))
