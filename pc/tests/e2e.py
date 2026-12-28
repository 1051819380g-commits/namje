# 설치판 시험: 진짜 프로그램을 켜고 브라우저로 처음부터 끝까지.  python3 pc/tests/e2e.py <프로그램> 
import json, os, subprocess, sys, tempfile, time, urllib.request, urllib.error, socket, copy
from playwright.sync_api import sync_playwright
EXE = sys.argv[1]; SHOT = os.environ.get('SHOT'); PORT = 8790; bad = 0
os.environ['NO_PROXY'] = os.environ['no_proxy'] = '*'
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('203.0.113.1', 9)); IP = s.getsockname()[0]
def ck(n, ok, x=''):
    global bad; bad += not ok; print('OK ' if ok else 'XX ', n, x)
def start(d, port=PORT):
    p = subprocess.Popen([EXE], env={**os.environ, 'BAECHI_DATA': d, 'BAECHI_PORT': str(port)}, stdout=subprocess.DEVNULL)
    for _ in range(50):
        try: urllib.request.urlopen(f'http://localhost:{port}/api/alive'); return p
        except Exception: time.sleep(.1)
def rq(m, u, b=None, h={}):
    r = urllib.request.Request(u, method=m, data=None if b is None else b if isinstance(b, bytes) else json.dumps(b).encode(), headers=h)
    try:
        with urllib.request.urlopen(r) as x: return x.status, x.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
d = tempfile.mkdtemp(); proc = start(d); L = f'http://localhost:{PORT}'; R = f'http://{IP}:{PORT}'; PCH = {'x-pc': '1'}
with sync_playwright() as p:
    b = p.chromium.launch(args=['--no-proxy-server'])
    errs = []
    def page(url, **kw):
        c = b.new_context(**kw); g = c.new_page(); g.on('pageerror', lambda e: errs.append(str(e))); g.on('dialog', lambda x: x.accept()); g.goto(url); return g
    def shot(g, n, full=False):
        if SHOT: g.screenshot(path=f'{SHOT}/{n}.png', full_page=full)
    # 1 설치
    M = page(L, viewport={'width': 1100, 'height': 900}); M.wait_for_selector('#setup:not([hidden])'); shot(M, '1_setup')
    st, _ = rq('GET', R + '/manage'); ck('다른 기기에서 관리 화면 막힘', st == 403)
    st, _ = rq('GET', L + '/manage', h={'Cf-Connecting-Ip': '1.2.3.4', 'Host': 'x.trycloudflare.com'}); ck('터널로 관리 화면 막힘', st == 403)
    st, _ = rq('GET', L + '/api/pc/init', h={**PCH, 'Host': 'evil.com'}); ck('주소 이름을 속인 요청 막힘', st == 403)
    st, _ = rq('GET', L + '/api/pc/init'); ck('다른 사이트가 몰래 부르기 막힘', st == 403)
    M.fill('#n', '한빛고등학교'); M.fill('#pa', 'ADMIN12345'); M.fill('#pt', 'TEACH67890'); M.click('#start')
    M.wait_for_selector('#addr:not([hidden])', timeout=20000); print('   ', M.inner_text('#u1')); time.sleep(.5); shot(M, '2_manage', True)
    # 2 접속 확인
    C = page(R + '/check', **p.devices['iPhone 13']); C.wait_for_selector('.ok'); shot(C, '3_check'); ck('휴대폰 접속 확인', '학교 안' in C.inner_text('#h'))
    time.sleep(3.3); ck('관리 화면에 접속 기록', '아이폰' in M.inner_text('#vt'))
    # 3 행정실·교원
    A = page(R + '/#ADMIN12345', viewport={'width': 1400, 'height': 900}); A.wait_for_function("role==='admin'"); shot(A, '4_admin'); ck('행정실 접속', A.title() == '한빛고등학교 실 배치도', A.title())
    T = page(R + '/#TEACH67890'); T.wait_for_function("role==='teacher'"); ck('교원 접속', True)
    N = page(R); time.sleep(1); ck('암호 없는 화면은 보기만', N.evaluate("role") == '' and N.evaluate("state.floors.length") == 5)
    T.evaluate("cur=0;sel=roomsOf(state.floors[0])[0].key;site=false;allView=false;reqForm=cur+':'+sel;render()"); T.fill('#r-text', '창문이 안 닫혀요'); t0 = time.time(); T.click('[data-reqsave]')
    reqs = "state.floors.flatMap(f=>roomsOf(f)).flatMap(r=>r.info.reqs||[]).filter(q=>!q.del).map(q=>q.t)"
    A.wait_for_function(f"({reqs}).length===1", timeout=15000); ck('보수요청이 행정실에 뜸', A.evaluate(reqs) == ['창문이 안 닫혀요'], f'{time.time()-t0:.1f}초')
    # 창 여러 개(같은 브라우저 8개)여도 막히지 않는가
    ctx = b.new_context(); many = []
    for i in range(8): g = ctx.new_page(); g.goto(R + '/#TEACH67890'); many.append(g)
    for g in many: g.wait_for_function("role==='teacher'", timeout=25000)
    ck('같은 브라우저 창 8개', True)
    for g in many[:-1]: g.close()
    # 권한
    ck('교원은 보수요청 삭제 못 함', rq('PATCH', R + '/db/.json', {'req/TEACH67890/x1': None, 'gate/TEACH67890': 1})[0] == 401)
    ck('교원은 본 자료 못 고침', rq('PATCH', R + '/db/.json', {'sec/ADMIN12345': {'s': '{}'}, 'gate/TEACH67890': 1})[0] == 401)
    ck('암호 없이 못 씀', rq('PATCH', R + '/db/.json', {'open': {'s': '{}'}})[0] == 401)
    ck('목록으로 암호 엿보기 막힘', all(rq('GET', R + f'/db/{k}.json')[1] == b'null' for k in ['', 'sec', 'gate', 'req', 'pub']))
    # PDF
    pdf = b'%PDF-1.4 test'; st, x = rq('POST', R + '/api/file', pdf, {'x-pw': 'ADMIN12345', 'x-name': '%EB%B3%B4%EC%A6%9D%EC%84%9C.pdf'}); fid = json.loads(x)['id']
    ck('보증서 PDF 올리고 보기', rq('GET', R + '/api/file/' + fid)[1] == pdf); ck('교원은 PDF 못 올림', rq('POST', R + '/api/file', pdf, {'x-pw': 'TEACH67890'})[0] == 403)
    # 4 껐다 켜기
    proc.terminate(); proc.wait(); time.sleep(3); proc = start(d); T.evaluate("cur=1;sel=roomsOf(state.floors[1])[0].key;reqForm=cur+':'+sel;render()"); T.fill('#r-text', '전등 고장'); T.click('[data-reqsave]')
    A.wait_for_function(f"({reqs}).length===2", timeout=30000); ck('껐다 켜도 자료가 남고 다시 이어짐', True)
    # 5 암호 바꾸기
    M.reload(); M.wait_for_selector('#more:not([hidden])'); M.click('#pwb'); M.fill('#na', 'ADMIN99999'); M.fill('#nt', 'TEACH99999'); M.click('#pws'); M.wait_for_selector('#pm.good')
    X = page(R + '/#TEACH99999'); X.wait_for_function("role==='teacher'"); X.wait_for_function(f"({reqs}).length===2"); ck('새 교원 암호로 보수요청 그대로', True)
    ck('옛 암호는 안 됨', rq('GET', R + '/db/sec/ADMIN12345.json')[1] == b'null')
    Y = page(R + '/#ADMIN99999'); Y.wait_for_function("role==='admin'"); ck('본 자료의 교원 암호도 바뀜', Y.evaluate('state.tpw') == 'TEACH99999')
    # 6 도면 바꾸기
    plan = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'web', 'sample-plan.json'))); plan['name'] = '한빛고 도면'; plan['buildings'][0]['floors'][0]['strips'][0]['rooms'][0][1] = '새 행정실'
    pf = os.path.join(d, 'new.json'); json.dump(plan, open(pf, 'w'), ensure_ascii=False); M.set_input_files('#pf2', pf); M.wait_for_function("/넣었습니다/.test(document.querySelector('#plm').textContent)", timeout=20000); print('   ', M.inner_text('#plm'))
    Z = page(R + '/#ADMIN99999'); Z.wait_for_function("role==='admin'"); Z.wait_for_function(f"({reqs}).length===2"); ck('새 도면 + 보수요청 유지', Z.evaluate("roomsOf(state.floors[0])[0].info.name") == '새 행정실')
    bp = copy.deepcopy(plan); bp['buildings'][0]['floors'][0]['strips'][0]['n'] = 11; st, x = rq('POST', L + '/api/pc/plan', bp, PCH); ck('잘못된 도면 거절', st == 400, json.loads(x)['error'])
    # 7 다른 PC로 옮기기
    st, z = rq('POST', L + '/api/pc/export', b'', PCH); d2 = tempfile.mkdtemp(); p2 = start(d2, 8791); st2, _ = rq('POST', 'http://localhost:8791/api/pc/import', z, PCH)
    W = page('http://localhost:8791/#ADMIN99999'); W.wait_for_function("role==='admin'"); W.wait_for_function(f"({reqs}).length===2"); ck('다른 PC로 자료 옮기기', st2 == 200 and rq('GET', 'http://localhost:8791/api/file/' + fid)[1] == pdf, f'{len(z)//1024}KB'); p2.terminate()
    # 8 암호 찍기 막기
    codes = [rq('GET', L + f'/db/sec/GUESS{i:05}.json', h={'Cf-Connecting-Ip': '9.9.9.9'})[0] for i in range(35)]; ck('암호 여러 번 틀리면 막힘', codes[0] == 200 and codes[-1] == 429); ck('다른 기기는 그대로', rq('GET', R + '/db/open.json')[0] == 200)
    ck('하루 백업', any(f.endswith('.zip') for f in os.listdir(d + '/backups')))
    M.wait_for_timeout(300); shot(M, '5_manage_end', True); ck('화면 오류 없음', not errs, errs[:4]); b.close()
proc.terminate(); print('실패', bad); sys.exit(bool(bad))
