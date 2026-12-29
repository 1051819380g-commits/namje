# 평면도로 도면 만들기 화면 시험(가짜 중계 서버).  python3 -I tests/make.py <실행 파일> [그림 폴더]
import http.server, json, os, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error
from playwright.sync_api import sync_playwright
os.environ['NO_PROXY'] = os.environ['no_proxy'] = 'localhost,127.0.0.1'
H = os.path.dirname(os.path.abspath(__file__)); shot = sys.argv[2] if len(sys.argv) > 2 else None
F = json.loads(subprocess.check_output(['node', '-e', 'console.log(JSON.stringify(require(process.argv[1])))', H + '/data/read5.js']))
W, HH = 1100, 520; got = []
class U(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers['Content-Length']))); got.append((s.headers['X-Plan-Code'], b['floor'], b['w'], b['h'], b['media'])); ok = s.headers['X-Plan-Code'] == 'TESTCODE1'
        k = b['w'] / W; f = next((x['read'] for x in F if x['name'] == b['floor']), None)
        o = {'ok': {'rooms': [{**r, 'pts': [[x * k, y * k] for x, y in r['pts']]} for r in f['rooms']], 'exits': [[x * k, y * k] for x, y in f.get('exits', [])], 'doors': [], 'unsure': ['시험 문장']}} if ok and f else {'error': '초대 코드가 맞지 않습니다'}
        s.send_response(200 if ok else 403); s.send_header('Content-Type', 'application/json'); s.end_headers(); s.wfile.write(b'  ' + json.dumps(o).encode())
up = http.server.ThreadingHTTPServer(('127.0.0.1', 0), U); threading.Thread(target=up.serve_forever, daemon=True).start()
d = tempfile.mkdtemp(); L = 'http://localhost:8798'
pr = subprocess.Popen([sys.argv[1]], env={**os.environ, 'BAECHI_DATA': d, 'BAECHI_PORT': '8798', 'BAECHI_PLAN_URL': 'http://127.0.0.1:%d/' % up.server_port}, stdout=subprocess.DEVNULL); time.sleep(1); bad = 0
def ck(n, ok, x=''):
    global bad; bad += not ok; print('  ok ' if ok else '실패 ', n, '' if ok else x)
try:
    try: urllib.request.urlopen(urllib.request.Request(L + '/make', headers={'X-Forwarded-For': '1.2.3.4'})); ck('다른 곳에서 막힘', False)
    except urllib.error.HTTPError as e: ck('다른 곳에서 막힘', e.code == 403)
    with sync_playwright() as p:
        b = p.chromium.launch(args=['--no-proxy-server']); M = b.new_page(viewport={'width': 1300, 'height': 900}); er = []; M.on('pageerror', lambda e: er.append(str(e))); M.on('dialog', lambda x: x.accept())
        M.goto(L); M.wait_for_selector('#setup:not([hidden])'); M.fill('#n', '시험학교'); M.click('#start'); M.wait_for_selector('#more:not([hidden])', timeout=30000)
        M.click('#mkb'); M.wait_for_selector('.bn'); M.fill('.bw', '60')
        pics = []
        for x in F:
            fp = os.path.join(d, x['name'] + '.png'); n = b.new_page(viewport={'width': W, 'height': HH}); n.set_content('<h1>' + x['name']); n.screenshot(path=fp); n.close(); pics.append(fp)
        M.set_input_files('section [type=file]', pics); M.wait_for_function('B[0].floors.length===%d' % len(F)); ck('층 이름 자동', M.evaluate("[...document.querySelectorAll('.nm')].map(x=>x.value).join()") == ','.join(x['name'] for x in F))
        # PDF: 여러 쪽이면 고르고, 쪽 글자에서 층 이름을 읽고, 끌어서 자른다. 확인 뒤 뺀다
        n = b.new_page(); n.set_content(''.join('<div style="page-break-after:always;height:900px"><h2>본관 %s 평면도</h2><div style="border:6px solid #000;width:400px;height:300px"></div></div>' % t for t in ('배치', '5 층', '지하2층'))); fp = os.path.join(d, '도면.pdf'); n.pdf(path=fp, format='A4'); n.close()
        M.set_input_files('section [type=file]', fp); M.wait_for_function("document.querySelectorAll('.pg').length>=3"); ck('쪽 이름', [M.locator('.pg').nth(i).inner_text().strip() for i in range(3)] == ['1쪽', '2쪽 · 5층', '3쪽 · 지하 2층'], M.locator('.pg').all_inner_texts())
        M.locator('.pg').nth(1).click(); M.locator('.pg').nth(2).click()
        if shot: M.locator('.pgs').scroll_into_view_if_needed(); M.screenshot(path=shot + '/pdf.png')
        M.click('.ok'); M.wait_for_function('B[0].floors.length===%d' % (len(F) + 2)); k = len(F); M.wait_for_selector('.fl >> nth=%d >> .cut' % k); ck('PDF 층 이름', M.evaluate('B[0].floors.slice(-2).map(f=>f.name.value).join()') == '5층,지하 2층')
        c = M.locator('.cut').nth(k); c.evaluate("e=>e.scrollIntoView({block:'center'})"); r = c.bounding_box(); M.mouse.move(r['x'] + 5, r['y'] + 5); M.mouse.down(); M.mouse.move(r['x'] + r['width'] * .7, r['y'] + r['height'] * .5, steps=4); M.mouse.up()
        z = M.evaluate('(async()=>{const f=B[0].floors.at(-2),i=await shrink(f.src,f.crop);return[f.crop,i.w,i.h]})()'); ck('자른 부분만 크게', .65 < z[0][2] < .75 and z[1] > 1300 and -(-z[1] // 28) * -(-z[2] // 28) <= 4784, z)
        for _ in range(2): M.locator('.fl .rm').last.click()
        M.fill('#code', 'WRONGCODE'); M.click('.rd >> nth=0'); M.wait_for_selector('.st.err'); ck('틀린 코드 알림', '초대 코드' in M.inner_text('.st.err')); ck('덜 읽으면 못 씀', M.is_disabled('#apply'))
        M.fill('#code', 'TESTCODE1')
        for i in range(len(F)): M.click('.rd >> nth=%d' % i)
        M.wait_for_function("document.querySelectorAll('.st.good').length===%d" % len(F)); ck('그림 크기', all(g[2] <= 2576 and -(-g[2] // 28) * -(-g[3] // 28) <= 4784 for g in got), got)
        M.locator('.pv').nth(1).locator('polygon').first.dispatch_event('click'); M.fill('.rn', '고친 이름'); M.press('.rn', 'Tab'); ck('이름 고침', '고친 이름' in M.locator('.pv').nth(1).inner_text() or M.locator('.pv').nth(1).locator('text >> nth=0').text_content() == '고친 이름')
        M.locator('.pv').nth(1).locator('polygon.on').dispatch_event('click'); n0 = M.evaluate('B[0].floors[1].read.exits.length'); M.locator('.pv').nth(1).locator('circle').first.click(); ck('출입구 빼기', M.evaluate('B[0].floors[1].read.exits.length') == n0 - 1)
        M.locator('.pv').nth(1).locator('.ex').click(); M.locator('.pv').nth(1).locator('svg').click(position={'x': 296, 'y': 229}); q = M.evaluate('B[0].floors[1].read.exits.at(-1)'); ck('출입구 넣기', M.evaluate('B[0].floors[1].read.exits.length') == n0 and M.evaluate('B[0].floors[1].sel') == -1, q)
        if shot: M.locator('.fl').nth(1).scroll_into_view_if_needed(); M.screenshot(path=shot + '/make.png')
        M.click('#apply'); M.wait_for_function("document.querySelector('#plm')&&/넣었/.test(document.querySelector('#plm').textContent)", timeout=40000); t = M.inner_text('#plm'); print('     ', t); ck('5개 층', t.startswith('5개 층')); ck('대피도', '모든 층' in t); ck('백업', bool([x for r, ds, fs in os.walk(d) for x in ds + fs if 'before-plan' in x]))
        ck('이름 남음', '고친 이름' in urllib.request.urlopen(L + '/plan.js').read().decode()); A = b.new_page(); A.goto(L + '/#' + M.evaluate('S.admin')); A.wait_for_function("role==='admin'"); A.wait_for_timeout(600); ck('저장된 도면', A.evaluate('state.floors.reduce((a,f)=>a+roomsOf(f).length,0)') == 83); ck('화면 오류 없음', not er, er)
        if shot: M.screenshot(path=shot + '/made.png')
        b.close()
finally: pr.terminate()
print('모두 통과' if not bad else '실패 %d' % bad); sys.exit(bool(bad))
