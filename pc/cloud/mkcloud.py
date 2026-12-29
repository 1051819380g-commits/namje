# 구름판 저장소를 만든다:  python3 pc/cloud/mkcloud.py <만들 폴더>   (web/과 cloud/을 모아 그대로 올릴 수 있는 모양으로)
import os, shutil, sys
H = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(H, '..', 'web'); O = sys.argv[1]
for x in ('public', 'src'): shutil.rmtree(os.path.join(O, x), ignore_errors=True)
shutil.copytree(W, os.path.join(O, 'public'), ignore=shutil.ignore_patterns('check.html', 'manage.html')); shutil.copytree(os.path.join(H, 'src'), os.path.join(O, 'src'))
for a, b in (('manage.html', 'public/manage.html'), ('zip.js', 'public/zip.js'), ('wrangler.jsonc', 'wrangler.jsonc'), ('package.json', 'package.json'), ('dev.vars.example', '.dev.vars.example'), ('README.md', 'README.md'), ('gitignore', '.gitignore')):
    if os.path.exists(os.path.join(H, a)): shutil.copy(os.path.join(H, a), os.path.join(O, b))
open(os.path.join(O, 'public', '_headers'), 'w').write('/*\n  X-Content-Type-Options: nosniff\n  X-Frame-Options: SAMEORIGIN\n  Referrer-Policy: no-referrer\n  X-Robots-Tag: noindex\n'); open(os.path.join(O, 'public', 'robots.txt'), 'w').write('User-agent: *\nDisallow: /\n')
