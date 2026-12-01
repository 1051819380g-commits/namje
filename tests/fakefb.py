# 가짜 Firebase RTDB: GET(.json, 스트림 포함), PATCH(여러 자리), 규칙 없음
import json
class FB:
    def __init__(s): s.root={}; s.patches=[]
    def get(s,path):
        n=s.root
        for k in [x for x in path.split('/') if x]:
            if not isinstance(n,dict) or k not in n: return None
            n=n[k]
        return n
    def set(s,path,v):
        ks=[x for x in path.split('/') if x]; n=s.root
        for k in ks[:-1]: n=n.setdefault(k,{})
        if v is None: n.pop(ks[-1],None)
        else: n[ks[-1]]=v
    def handler(s,route):
        r=route.request; u=r.url.split('firebaseio.com',1)[1]; path,_,q=u.partition('?'); path=path[:-5] if path.endswith('.json') else path
        if r.method=='PATCH':
            b=json.loads(r.post_data); s.patches.append(b)
            for k,v in b.items(): s.set(path.rstrip('/')+'/'+k if path.strip('/') else k, v)
            return route.fulfill(status=200, body='{}', headers={'access-control-allow-origin':'*'})
        v=s.get(path)
        if 'shallow=true' in q and isinstance(v,dict): v={k:True for k in v}
        if 'text/event-stream' in (r.headers.get('accept') or ''):
            return route.fulfill(status=200, headers={'content-type':'text/event-stream','access-control-allow-origin':'*'}, body='event: put\ndata: '+json.dumps({'path':'/','data':v})+'\n\n')
        return route.fulfill(status=200, body=json.dumps(v), headers={'access-control-allow-origin':'*'})
