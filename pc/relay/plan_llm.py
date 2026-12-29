"""/plan — 배치도 설치판(타교용)의 평면도 읽기 중계(2026-12-29). 평면도 한 층 그림을 받아 실 이름·모양을 JSON으로 돌려준다.
키는 llm.py와 같은 파일에서 매번 읽는다(로그·응답에 남기지 않음). 물음글·모델·상한은 서버가 정하고, 받는 것은 그림과 층 이름뿐이다.
초대 코드: plan_codes.json {"코드": "학교 이름"}. 지우면 그 학교는 바로 못 쓴다.
한도: 하루 GN_PLAN_USD(기본 5)달러, 코드당 하루 GN_PLAN_CODE(기본 40)층, 한국 시간 자정 기준. 기록 planlog/날짜.jsonl 에 학교 이름·토큰·금액·상태만(그림은 남기지 않음)."""
import hmac, json, os, threading, time, urllib.error, urllib.request
import llm

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR, CODES = os.path.join(HERE, 'planlog'), os.path.join(HERE, 'plan_codes.json')
URL, MODEL, MAX_OUT = 'https://api.anthropic.com/v1/messages', 'claude-opus-5-6', 32000
USD_IN, USD_OUT = 4 / 1e6, 20 / 1e6   # MODEL 요금(2026-12-29 확인). 모델을 바꾸면 함께 고친다
PER_DAY, PER_CODE = float(os.environ.get('GN_PLAN_USD', '5')), int(os.environ.get('GN_PLAN_CODE', '40'))
MAX_BODY = 9_000_000
_lock, _busy = threading.Lock(), threading.BoundedSemaphore(3)
USES = ['교실', '특별실', '관리', '지원', '화장실', '공용', '창고']
XY = {'type': 'array', 'items': {'type': 'number'}}
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['rooms', 'exits', 'doors', 'unsure'], 'properties': {
    'rooms': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['name', 'use', 'pts'], 'properties': {
        'name': {'type': 'string'}, 'use': {'type': 'string', 'enum': USES}, 'pts': {'type': 'array', 'items': XY}}}},
    'exits': {'type': 'array', 'items': XY}, 'doors': {'type': 'array', 'items': XY}, 'unsure': {'type': 'array', 'items': {'type': 'string'}}}}
ASK = '''이 그림은 학교 건물 한 층(%s)의 평면도입니다. 배치도 프로그램에 넣을 수 있게 실의 모양과 이름을 읽어 주세요. 그림 크기는 가로 %d, 세로 %d픽셀입니다.

모든 좌표는 이 그림의 픽셀 좌표 [x, y]입니다(왼쪽 위가 0, 0).

rooms: 바닥이 있는 모든 공간을 빠짐없이.
- pts는 벽 안쪽 모서리를 한 방향으로 돈 꼭짓점. 네모난 실은 4개, ㄱ자나 비스듬한 실은 필요한 만큼.
- 맞붙은 두 실은 같은 벽선을 쓰도록 좌표를 맞춥니다. 비스듬한 벽을 함께 쓰는 두 실은 그 벽의 같은 꼭짓점을 씁니다. 실끼리 겹치지 않게 합니다.
- name은 그림에 적힌 글자 그대로. 이름이 없는 계단은 "계단실", 복도는 "복도", 넓은 통로는 "홀". 용도를 알 수 없는 빈 공간은 "이름 없음".
- 복도·홀·현관·방풍실도 반드시 하나의 실로 넣습니다. 실에서 나온 사람이 계단이나 바깥문까지 걸어갈 수 있게, 복도와 홀이 양쪽 실·계단과 맞닿아야 합니다.
- 위아래로 뚫린 곳(X표, OPEN), 승강기, 파이프 공간, 발코니 바깥, 옥상은 넣지 않습니다.
- use: 교실(학급 교실), 특별실(과학실·도서실·강당 등), 관리(행정실·교무실·교장실 등), 지원(보건실·급식실·휴게실·기계실 등), 화장실, 공용(복도·홀·현관·계단), 창고.
exits: 건물 밖으로 바로 나가는 문의 가운데 점. 없으면 빈 목록.
doors: 문 표시(호 모양이나 벽이 끊긴 곳)가 분명한 실 출입문의 가운데 점. 잘 안 보이면 넣지 않습니다.
unsure: 글자나 경계가 흐려 사람이 확인해야 할 것을 짧은 한국어 문장으로. 없으면 빈 목록.'''

def codes():
    try: c = json.load(open(CODES, encoding='utf-8')); return c if isinstance(c, dict) else {}
    except (OSError, ValueError): return {}

def who(code):
    return next((n for c, n in codes().items() if len(c) >= 8 and hmac.compare_digest(c.encode(), str(code).encode())), None)

def used(day, name):
    usd = n = 0
    try:
        for line in open(os.path.join(LOG_DIR, day + '.jsonl'), encoding='utf-8'):
            r = json.loads(line); usd += r['usd']; n += r['who'] == name
    except (OSError, ValueError): pass
    return usd, n

def record(name, status, tin, tout):
    day = llm.kst_day()
    try:
        with _lock:
            os.makedirs(LOG_DIR, exist_ok=True)
            with open(os.path.join(LOG_DIR, day + '.jsonl'), 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': time.strftime('%H:%M:%S'), 'who': name, 'status': status, 'in': tin, 'out': tout, 'usd': round(tin * USD_IN + tout * USD_OUT, 4)}, ensure_ascii=False) + '\n')
    except OSError: pass

def clean(b):
    """받은 몸통 → (그림 형식, 그림, 층 이름, 가로, 세로) 또는 오류 문구"""
    if not isinstance(b, dict): return None, '잘못된 요청입니다'
    m, d, f = b.get('media'), b.get('image'), str(b.get('floor') or '')[:30].replace('\n', ' ')
    try: w, h = int(b.get('w')), int(b.get('h'))
    except (TypeError, ValueError): return None, '그림 크기가 없습니다'
    if m not in ('image/png', 'image/jpeg', 'image/webp') or not isinstance(d, str) or not 100 < len(d) <= 8_500_000: return None, 'PNG·JPG·WEBP 그림만 됩니다(6MB까지)'
    if not (100 <= w <= 2576 and 100 <= h <= 2576) or -(-w // 28) * -(-h // 28) > 4784: return None, '그림이 너무 크거나 작습니다'
    return (m, d, f or '층 이름 없음', w, h), None

def check(o):
    """모델이 준 JSON에서 쓸 수 있는 실만 남긴다"""
    pt = lambda p: isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) and -50 <= v <= 3000 for v in p)
    o['rooms'] = [r for r in o['rooms'] if len(r['pts']) >= 3 and all(map(pt, r['pts']))][:300]
    for k in ('exits', 'doors'): o[k] = [p for p in o[k] if pt(p)][:300]
    if not o['rooms']: raise ValueError('no rooms')
    return o

def ask(arg, key, beat):
    """그림을 보내 (결과, 입력 토큰, 출력 토큰). 생각하는 동안 beat()를 불러 연결을 살려 둔다"""
    m, d, f, w, h = arg
    req = {'model': MODEL, 'max_tokens': MAX_OUT, 'stream': True, 'output_config': {'format': {'type': 'json_schema', 'schema': SCHEMA}},
           'messages': [{'role': 'user', 'content': [{'type': 'image', 'source': {'type': 'base64', 'media_type': m, 'data': d}, 'transformations': {'oversized_image': 'error'}}, {'type': 'text', 'text': ASK % (f, w, h)}]}]}
    up = urllib.request.Request(URL, data=json.dumps(req).encode(), method='POST', headers={'x-api-key': key, 'anthropic-version': '2026-10-21', 'content-type': 'application/json'})
    text, tin, tout, stop, last = [], 0, 0, None, 0
    try:
        with urllib.request.urlopen(up, timeout=120) as r:
            for line in r:
                if time.time() - last > 4: beat(); last = time.time()
                if not line.startswith(b'data: '): continue
                e = json.loads(line[6:]); t = e.get('type')
                if t == 'message_start': tin = e['message']['usage'].get('input_tokens', 0)
                elif t == 'content_block_delta' and e['delta'].get('type') == 'text_delta': text.append(e['delta']['text'])
                elif t == 'message_delta': tout = e.get('usage', {}).get('output_tokens', tout); stop = e['delta'].get('stop_reason')
                elif t == 'error': return None, 'AI가 잠시 바쁩니다. 조금 뒤 다시 해 주세요', tin, tout, 529
    except urllib.error.HTTPError as e:
        kind = ''
        try: kind = json.loads(e.read()).get('error', {}).get('message', '')[:160]
        except (ValueError, OSError): pass
        return None, ('크레딧이 떨어졌습니다. 관리자에게 알려 주세요' if 'credit' in kind else 'AI 호출 실패(%d)' % e.code), 0, 0, e.code
    except (OSError, ValueError): return None, 'AI와 연결이 끊겼습니다. 다시 해 주세요', tin, tout, 502
    if stop == 'max_tokens': return None, '한 층에 실이 너무 많아 끝까지 읽지 못했습니다. 그림을 나눠 주세요', tin, tout, 200
    try: return check(json.loads(''.join(text))), None, tin, tout, 200
    except (ValueError, KeyError, TypeError): return None, '도면을 읽지 못했습니다. 더 또렷한 그림으로 해 주세요', tin, tout, 200

def post(h, ip):
    fail = lambda c, m: llm.reply(h, c, json.dumps({'error': m}, ensure_ascii=False).encode())
    name = who(h.headers.get('X-Plan-Code') or '')
    if not name: return fail(403, '초대 코드가 맞지 않습니다')
    try:
        n = int(h.headers.get('Content-Length') or 0)
        if not 0 < n <= MAX_BODY: return fail(413, '그림이 너무 큽니다')
        arg, bad = clean(json.loads(h.rfile.read(n)))
    except (ValueError, TypeError, OSError): return fail(400, '잘못된 요청입니다')
    if bad: return fail(400, bad)
    usd, cnt = used(llm.kst_day(), name)
    if usd >= PER_DAY or cnt >= PER_CODE: return fail(429, '오늘 쓸 수 있는 양을 다 썼습니다. 내일 다시 해 주세요')
    try: key = open(llm.KEY_FILE, encoding='utf-8').read().strip()
    except OSError: return fail(503, '중계 서버에 키가 없습니다')
    if not _busy.acquire(blocking=False): return fail(503, '다른 학교가 쓰는 중입니다. 잠시 뒤 다시 해 주세요')
    try:
        h.send_response(200); h.send_header('Content-Type', 'application/json; charset=utf-8'); h.send_header('Cache-Control', 'no-store'); h.end_headers(); h.close_connection = True
        def beat(): h.wfile.write(b' '); h.wfile.flush()   # JSON 앞의 빈칸은 읽을 때 무시된다
        beat(); out, err, tin, tout, st = ask(arg, key, beat); record(name, st, tin, tout)
        h.wfile.write(json.dumps({'error': err} if err else {'ok': out}, ensure_ascii=False).encode())
    except OSError: pass   # 받는 쪽이 먼저 끊음
    finally: _busy.release()
