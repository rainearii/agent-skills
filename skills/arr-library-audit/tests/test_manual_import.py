"""Offline: rejected files are only submitted with --force; files with no matching target never are.
Run: python3 tests/test_manual_import.py"""
import io, os, sys, contextlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import arr, manual_import as mi

ITEMS = [
    {'path': '/d/ok.mkv', 'quality': {}, 'releaseType': 'seasonPack', 'series': {'id': 1}, 'episodes': [{'id': 11}], 'rejections': []},
    {'path': '/d/rej.mkv', 'quality': {}, 'series': {'id': 1}, 'episodes': [{'id': 12}],
     'rejections': [{'reason': 'Not an upgrade'}]},
    {'path': '/d/none.mkv', 'quality': {}, 'rejections': [{'reason': 'Unknown series'}]},
]

def run(*flags):
    sent, ids = [], {11: 0, 12: 5}
    global bodies; bodies = []
    def sonarr(route, body=None, method='GET'):
        if route.startswith('manualimport'): return ITEMS
        if route == 'command' and method == 'POST':
            sent.extend(f['path'] for f in body['files']); bodies.extend(body['files'])
            for f in body['files']:
                for e in f['episodeIds']: ids[e] += 100
            return {'id': 1}
        if route.startswith('command/'): return {'status': 'completed'}
        if route.startswith('episode/'): return {'episodeFileId': ids[int(route.split('/')[1])]}
        raise AssertionError(route)
    arr.sonarr = sonarr
    sys.argv = ['manual_import.py', 'sonarr', '/d', '--confirm', *flags]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try: mi.main()
        except SystemExit: pass
    return sent, out.getvalue()

fails = 0
def check(name, cond):
    global fails
    print(('PASS ' if cond else 'FAIL ') + name); fails += not cond

sent, out = run()
check('no --force: only the clean file is sent', sent == ['/d/ok.mkv'])
check('no --force: rejection printed with hint', 'REJECT\t/d/rej.mkv\tNot an upgrade (--force' in out)
sent, out = run('--force')
check('--force: rejected file with a target is sent', sent == ['/d/ok.mkv', '/d/rej.mkv'])
check('--force: file with no target is never sent', '/d/none.mkv' not in sent and 'REJECT\t/d/none.mkv' in out)
check('--force: import verified for both', 'submitted 2, imported 2' in out)
check('releaseType passed through (season pack custom formats)', bodies[0].get('releaseType') == 'seasonPack')
sys.exit(1 if fails else 0)
