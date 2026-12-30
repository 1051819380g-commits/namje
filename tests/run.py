# 배치도 회귀 시험 — 가짜 Firebase(fakefb.py)로 여러 기기를 흉내 내 보수요청·일정 동기화를 확인한다.
# 쓰는 법:  pip install playwright && playwright install chromium
#           python3 -I tests/run.py            (저장소 맨 위에서. 진짜 학교 자료에는 접속하지 않는다)
# 결과: 항목마다 PASS/FAIL, 하나라도 FAIL이면 끝 코드 1.
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakefb import FB
from playwright.sync_api import sync_playwright

HTML = open(os.environ.get('NAMJE_HTML') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'index.html'), encoding='utf-8').read()   # NAMJE_HTML=다른 파일 로 바꿔 시험할 수 있다
URL = 'https://namje.test/'
fails = []
def check(name, ok, got=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  ← {got}')); ok or fails.append(name)

with sync_playwright() as p:
    b = p.chromium.launch(); fb = FB(); calls = []; errs = []
    def serve(ctx, down=None):
        ctx.route(URL, lambda r: r.fulfill(status=200, body=HTML, headers={'content-type': 'text/html; charset=utf-8'}))
        ctx.route('**/sw.js', lambda r: r.fulfill(status=404, body=''))
        ctx.route('**/api/push', lambda r: (calls.append(json.loads(r.request.post_data)), r.fulfill(status=200, body='{}')))
        ctx.route('**/*firebaseio.com/**', lambda r: r.abort() if down and down[0] and r.request.method == 'PATCH' else fb.handler(r))
    def device(pw, down=None, init=''):
        ctx = b.new_context(); serve(ctx, down); pg = ctx.new_page(); pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.add_init_script(f"if(!localStorage.getItem('cwn-baechi-v1-pw'))localStorage.setItem('cwn-baechi-v1-pw','{pw}');" + init)
        pg.goto(URL); pg.wait_for_timeout(1500); return pg
    def reqs(sc=False): return sorted((v.get('t') or v.get('who')) for v in (fb.get('req/tchpw') or {}).values() if bool(v.get('sc')) == sc and not v.get('del'))
    def form(pg, i, text):
        pg.evaluate(f"cur=1;sel=roomsOf(state.floors[1])[{i}].key;site=false;allView=false;reqForm=cur+':'+sel;render()"); pg.fill('#r-text', text); pg.click('[data-reqsave]'); pg.wait_for_timeout(1300)

    # 서버 자료: 기본 도면, 행정실 암호 admpw, 교원 암호 tchpw
    ctx = b.new_context(); serve(ctx); pg = ctx.new_page(); pg.goto(URL); pg.wait_for_timeout(300)
    st = pg.evaluate("state.tpw='tchpw';state.reqWiped=REQ_WIPE;JSON.stringify(state)")
    pub = pg.evaluate("JSON.stringify({...state,items:[],log:[],tpw:'',cctv:[],cctvP:[]},(k,v)=>k==='reqs'||k==='works'||k==='sched'?undefined:v)"); ctx.close()
    fb.set('sec/admpw', {'s': st, 't': 1}); fb.set('pub/tchpw', {'s': pub, 't': 1}); fb.set('tw/tchpw', {'s': json.dumps({'items': [], 'memo': {}}), 't': 1})

    a = device('admpw'); t = device('tchpw')
    check('역할: 행정실·교원으로 들어감', a.evaluate('role') == 'admin' and t.evaluate('role') == 'teacher', (a.evaluate('role'), t.evaluate('role')))
    # 1 교원 등록 + 사진 → 1건, 알림 1번
    form(t, 2, '교원 요청'); t.evaluate("(()=>{const q=findSel().info.reqs.find(x=>x.t==='교원 요청');q.ph=['p1'];save()})()"); t.wait_for_timeout(1300)
    check('교원 등록 → 서버 1건', reqs() == ['교원 요청'], reqs())
    check('알림은 만든 기기에서 1번', [c['act'] for c in calls] == ['new'], calls)
    # 2 행정실 등록 후 다시 열기 두 번 → 늘어나지 않음
    form(a, 3, '행정실 요청'); a.reload(); a.wait_for_timeout(2000); a.reload(); a.wait_for_timeout(2000)
    check('다시 열어도 요청이 늘지 않음', reqs() == ['교원 요청', '행정실 요청'], reqs())
    # 3 서버에서 지운 요청이 기기를 다시 열어도 되살아나지 않음
    for k, v in list((fb.get('req/tchpw') or {}).items()):
        if v.get('t') == '행정실 요청': fb.set('req/tchpw/' + k, None)
    a.reload(); a.wait_for_timeout(2000); t.reload(); t.wait_for_timeout(2000)
    check('지운 요청이 되살아나지 않음', reqs() == ['교원 요청'], reqs())
    # 4 교원 등록 직후 본 자료가 바뀌어도 요청이 남음
    t.evaluate("cur=1;sel=roomsOf(state.floors[1])[4].key;site=false;allView=false;reqForm=cur+':'+sel;render()"); t.fill('#r-text', '경합 요청')
    t.evaluate("(()=>{document.querySelector('[data-reqsave]').click(); remote=%s; applyRemote();})()" % json.dumps(pub)); t.wait_for_timeout(2000)
    check('등록 직후 본 자료가 바뀌어도 올라감', '경합 요청' in reqs(), reqs())
    # 5 일정 등록 후 다시 열기 → 1건
    t.evaluate("(async()=>{await scAdd(1, roomsOf(state.floors[1])[5].key, {d:'2026-12-10',s:'09:00',e:'10:00',who:'일정시험',t:'',rep:'',until:''});save()})()"); t.wait_for_timeout(1500)
    t.reload(); t.wait_for_timeout(2000); a.reload(); a.wait_for_timeout(2000)
    check('일정도 늘지 않음', reqs(True) == ['일정시험'], reqs(True))
    # 6 인터넷이 끊긴 채 등록 → 다시 이어지면 1건만
    down = [True]; c = device('tchpw', down=down); form(c, 6, '끊김 중 요청')
    check('끊긴 동안은 안 올라감', '끊김 중 요청' not in reqs(), reqs())
    down[0] = False; c.reload(); c.wait_for_timeout(2500); c.reload(); c.wait_for_timeout(2500)
    check('다시 이어지면 1건만 올라감', reqs().count('끊김 중 요청') == 1, reqs())
    # 7 두 기기가 같은 요청을 거의 동시에 고침: 행정실 '완료' + 늦게 받은 교원 기기의 사진 붙이기 → 둘 다 남아야 함
    def node(t_): return next((v for v in (fb.get('req/tchpw') or {}).values() if v.get('t') == t_), None)
    a.evaluate("(()=>{for(const f of state.floors)for(const r of roomsOf(f))for(const q of r.info.reqs||[])if(q.t==='교원 요청'){q.done=true;q.dd=today()}save()})()"); a.wait_for_timeout(900)
    t.evaluate("(()=>{for(const f of state.floors)for(const r of roomsOf(f))for(const q of r.info.reqs||[])if(q.t==='교원 요청'){q.ph=[...(q.ph||[]),'p2']}save()})()"); t.wait_for_timeout(1500)
    n = node('교원 요청') or {}
    check('동시에 고쳐도 완료·사진 둘 다 남음', n.get('done') is True and 'p2' in (n.get('ph') or []), {k: n.get(k) for k in ('done', 'ph')})
    # 8 다른 기기에서 지운 요청을 늦게 받은 기기가 고쳐도 되살아나지 않음
    for k, v in list((fb.get('req/tchpw') or {}).items()):
        if v.get('t') == '경합 요청': fb.set('req/tchpw/' + k, None)
    t.evaluate("(()=>{for(const f of state.floors)for(const r of roomsOf(f))for(const q of r.info.reqs||[])if(q.t==='경합 요청'){q.ph=['p3']}save()})()"); t.wait_for_timeout(1500)
    check('지운 요청을 늦게 고쳐도 되살아나지 않음', node('경합 요청') is None, reqs())
    # 9 문 고치기(CCTV처럼): 어림 문 끌어 옮기기 → 놓기 → 지우기 → 처음대로, 교원 화면에도 반영
    a.reload(); a.wait_for_timeout(1800); a.set_viewport_size({'width': 1500, 'height': 950}); a.evaluate('es.close()')   # 가짜 서버는 스트림이 끊겨 3초마다 옛 자료를 다시 보내므로 끊어 둔다
    a.evaluate("site=false;allView=false;cur=state.floors.findIndex(f=>f.bld===MS2&&f.name==='3층');render()"); base = a.evaluate("JSON.stringify(evacRoutes(state.floors[cur],roomsOf(state.floors[cur])).dist)")
    a.evaluate("$('drEditBtn').click()"); a.wait_for_timeout(400); ng = a.locator('.drm.g').count()
    fl = "state.floors[cur].dr"
    def mid(loc): r = loc.bounding_box(); return r['x'] + r['width'] / 2, r['y'] + r['height'] / 2
    h = a.locator('.drm.g .d').nth(1); x, y = mid(h); a.mouse.move(x, y); a.mouse.down(); a.mouse.move(x + 8, y + 2); a.mouse.move(x + 30, y + 3, steps=4); a.mouse.up(); a.wait_for_timeout(900)
    d = a.evaluate(fl); check('어림 문을 끌면 실 문이 됨', bool(d) and len(d['r']) == 1 and not d['x'] and a.locator('.drm.g').count() < ng, d)
    check('옮긴 문으로 대피 거리가 바뀜', a.evaluate("JSON.stringify(evacRoutes(state.floors[cur],roomsOf(state.floors[cur])).dist)") != base)
    if os.environ.get('SHOT'): a.screenshot(path=os.environ['SHOT'])
    a.evaluate("cur=state.floors.findIndex(f=>f.bld===MS2&&f.name==='1층');render();autoZoom()"); a.wait_for_timeout(300); nx, nr = a.locator('.drm.x').count(), a.locator('.drm.r').count()
    x, y = mid(a.locator('.drm.x .d').first); a.click('#drAdd'); a.mouse.click(x + 90, y); a.wait_for_timeout(900)
    d = a.evaluate(fl); check('바깥벽에 놓으면 출입구', bool(d) and len(d['x']) == nx + 1 and len(d['r']) == nr and d['x'][-1][2:4] == [0, -1], d)
    a.mouse.click(*mid(a.locator('.drm.x .d').last)); a.wait_for_selector('#askDlg[open]'); a.click('#askOk'); a.wait_for_timeout(900)
    check('눌러서 지우기', a.evaluate(fl + ".x.length") == nx, a.evaluate(fl))
    t.reload(); t.wait_for_timeout(2000); check('교원 기기에도 고친 문', t.evaluate("state.floors.filter(f=>f.dr).length") == 2 and t.evaluate("drOn()") is False)
    a.click('#drReset'); a.wait_for_selector('#askDlg[open]'); a.click('#askOk'); a.wait_for_timeout(900); check('문 처음대로', a.evaluate("!state.floors[cur].dr") and a.locator('.drm.x').count() == nx)
    a.evaluate("$('drEditBtn').click()"); check('끄면 손잡이가 사라짐', a.locator('.drm').count() == 0)
    # 10 교문 고치기(전체 배치): 끌기 → 놓기 → 이름·차량 → 지우기 → 처음대로, 돌린 각도에서도 손끝을 따라옴
    a.evaluate("site=true;siteLv=null;rotDeg=70;tilt=.6;$('drEditBtn').click()"); a.wait_for_timeout(500); n0 = a.locator('.gate').count(); dots = a.locator('.gate circle')
    x, y = mid(dots.nth(1)); r0 = a.evaluate('rotDeg'); a.mouse.move(x, y); a.mouse.down(); a.mouse.move(x + 20, y - 10, steps=3); a.mouse.move(x + 60, y - 30, steps=5); a.wait_for_timeout(100); x2, y2 = mid(dots.nth(1))
    check('교문이 손끝을 따라옴', abs(x2 - x - 60) < 3 and abs(y2 - y + 30) < 3 and a.evaluate('rotDeg') == r0, (x2 - x, y2 - y)); a.mouse.up(); a.wait_for_timeout(900); check('옮긴 뒤 창이 안 뜸', not a.locator('#gtDlg[open]').count())
    a.click('#drAdd'); x, y = mid(dots.nth(1)); a.mouse.click(x + 45, y + 5); a.wait_for_selector('#gtDlg[open]'); a.fill('#gt-n', '주차장 쪽문'); a.check('#gt-c'); a.click('#gtDlg button.primary'); a.wait_for_timeout(900)
    if os.environ.get('SHOT'): a.screenshot(path=os.environ['SHOT'].replace('.png', '2.png'))
    t.reload(); t.wait_for_timeout(2000); check('교원 화면에도 새 교문', '주차장 쪽문' in t.evaluate("site=true,render(),$('sGate')?.textContent||document.querySelector('#sGate').textContent") and t.locator('.gate').count() == n0 + 1 and t.evaluate('gtOn()') is False)
    a.mouse.click(*mid(dots.nth(n0))); a.wait_for_selector('#gtDlg[open]'); a.click('#gtDel'); a.wait_for_selector('#askDlg[open]'); a.click('#askOk'); a.wait_for_timeout(900); check('교문 지우기', a.locator('.gate').count() == n0 and not a.locator('#gtDlg[open]').count())
    a.click('#gtReset'); a.wait_for_selector('#askDlg[open]'); a.click('#askOk'); a.wait_for_timeout(900); check('교문 처음대로', a.evaluate('!state.gates')); a.evaluate("$('drEditBtn').click()")
    # 7 화면 오류 없음
    check('화면 오류(pageerror) 없음', not errs, errs[:3])
    b.close()
print(f'\n{"모두 통과" if not fails else str(len(fails)) + "개 실패: " + ", ".join(fails)}'); sys.exit(1 if fails else 0)
