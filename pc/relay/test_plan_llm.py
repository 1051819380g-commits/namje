# 가짜 AI 서버로 통로 시험(진짜 키·요금 없이).  python3 test_plan_llm.py <llm.py가 있는 폴더>
import base64, http.server, json, os, sys, tempfile, threading, time, urllib.error, urllib.request
sys.path[:0] = [sys.argv[1], os.path.dirname(os.path.abspath(__file__))]
import llm, plan_llm as P
t = tempfile.mkdtemp(); P.LOG_DIR = t + '/log'; P.CODES = t + '/codes.json'; llm.KEY_FILE = t + '/key'; open(llm.KEY_FILE, 'w').write('test-key'); json.dump({'TESTCODE1': '시험학교'}, open(P.CODES, 'w'))
seen = {}; ans = {'rooms': [{'name': '1-1', 'use': '교실', 'pts': [[10, 10], [90, 10], [90, 80], [10, 80]]}, {'name': 'x', 'use': '창고', 'pts': [[1, 1]]}], 'exits': [], 'doors': [[1, 2]], 'unsure': []}
class U(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_POST(s):
        seen['b'] = json.loads(s.rfile.read(int(s.headers['Content-Length']))); seen['h'] = dict(s.headers); s.send_response(200); s.end_headers()
        def ev(d): s.wfile.write(b'event: x\ndata: ' + json.dumps(d).encode() + b'\n\n'); s.wfile.flush()
        ev({'type': 'message_start', 'message': {'usage': {'input_tokens': 5000}}}); j = json.dumps(ans, ensure_ascii=False)
        for i in range(0, len(j), 40): ev({'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': j[i:i + 40]}})
        ev({'type': 'message_delta', 'delta': {'stop_reason': 'end_turn'}, 'usage': {'output_tokens': 2000}})
class S(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_POST(s): P.post(s, '1.1.1.1')
def up(H): x = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=x.serve_forever, daemon=True).start(); return 'http://127.0.0.1:%d' % x.server_port
P.URL = up(U); base = up(S); op = urllib.request.build_opener(urllib.request.ProxyHandler({})); urllib.request.install_opener(op)
def go(code, **k):
    b = {'image': base64.b64encode(b'x' * 300).decode(), 'media': 'image/png', 'w': 800, 'h': 600, 'floor': '1층', **k}
    try: r = urllib.request.urlopen(urllib.request.Request(base, json.dumps(b).encode(), {'X-Plan-Code': code})); return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
assert go('wrong')[0] == 403 and go('')[0] == 403 and 'b' not in seen
assert go('TESTCODE1', w=5000)[0] == 400 and go('TESTCODE1', media='text/html')[0] == 400
s, r = go('TESTCODE1'); assert s == 200 and len(r['ok']['rooms']) == 1 and seen['b']['model'] == P.MODEL and '1층' in seen['b']['messages'][0]['content'][1]['text'], r
log = open(P.LOG_DIR + '/' + llm.kst_day() + '.jsonl').read(); assert '"usd": 0.06' in log and 'test-key' not in log
ans['rooms'] = []; assert 'error' in go('TESTCODE1')[1]
P.PER_DAY = .1; assert go('TESTCODE1')[0] == 429
print('통로 시험 통과')
