"""Small clients for Sonarr, Radarr, Prowlarr, Deluge and Plex. Standard library only.

Config comes from the environment, never from arguments:
  SONARR_URL  SONARR_API_KEY   (or SONARR_API_KEY_FILE)
  RADARR_URL  RADARR_API_KEY   (or RADARR_API_KEY_FILE)
  PROWLARR_URL PROWLARR_API_KEY (or PROWLARR_API_KEY_FILE)
  DELUGE_URL  DELUGE_PASSWORD  (or DELUGE_PASSWORD_FILE)   e.g. http://host:8112
  PLEX_URL    PLEX_TOKEN       (or PLEX_TOKEN_FILE)
CLI:
  arr.py missing                 series with aired, monitored episodes that have no file
  arr.py get sonarr|radarr|prowlarr ROUTE   raw GET, JSON to stdout
"""
import http.cookiejar, json, os, sys, urllib.request

DEFAULTS = {'SONARR': 'http://localhost:8989', 'RADARR': 'http://localhost:7878',
            'PROWLARR': 'http://localhost:9696', 'DELUGE': 'http://localhost:8112',
            'PLEX': 'http://localhost:32400'}


def setting(name):
    if os.environ.get(name):
        return os.environ[name].strip()
    path = os.environ.get(name + '_FILE')
    if path:
        with open(os.path.expanduser(path)) as f:
            return f.read().strip()
    raise SystemExit(f'set {name} or {name}_FILE')


def url(app):
    return os.environ.get(app + '_URL', DEFAULTS[app]).rstrip('/')


def _call(full, headers, data=None, method=None, timeout=120, opener=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(full, data=body, method=method,
                                 headers={'Content-Type': 'application/json', 'Accept': 'application/json', **headers})
    with (opener.open if opener else urllib.request.urlopen)(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def _arr(app, version):
    def call(route, data=None, method=None):
        return _call(f'{url(app)}/api/{version}/{route}', {'X-Api-Key': setting(app + '_API_KEY')}, data, method)
    return call


sonarr = _arr('SONARR', 'v3')
radarr = _arr('RADARR', 'v3')
prowlarr = _arr('PROWLARR', 'v1')

_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def deluge(method, params=()):
    d = _call(url('DELUGE') + '/json', {}, {'method': method, 'params': list(params), 'id': 1},
              timeout=60, opener=_opener)
    if d.get('error'):
        raise RuntimeError(d['error'])
    return d['result']


def deluge_login():
    if not deluge('auth.login', [setting('DELUGE_PASSWORD')]):
        raise SystemExit('Deluge login failed')


def plex(route):
    return _call(url('PLEX') + route, {'X-Plex-Token': setting('PLEX_TOKEN')})


def missing():
    """Yield (title, missing, [S01E02, ...]) for series with aired monitored episodes lacking files."""
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    for s in sonarr('series'):
        st = s.get('statistics', {})
        n = st.get('episodeCount', 0) - st.get('episodeFileCount', 0)
        if n <= 0:
            continue
        eps = [e for e in sonarr(f"episode?seriesId={s['id']}")
               if e['monitored'] and not e['hasFile'] and e.get('airDateUtc', '9') < now]
        yield s['title'], len(eps), [f"S{e['seasonNumber']:02}E{e['episodeNumber']:02}" for e in eps]


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['missing']:
        for title, n, eps in missing():
            if n:
                print(f'{n}\t{title}\t{" ".join(eps[:20])}{" ..." if len(eps) > 20 else ""}')
    elif a[:1] == ['get'] and len(a) == 3:
        print(json.dumps({'sonarr': sonarr, 'radarr': radarr, 'prowlarr': prowlarr}[a[1]](a[2]), indent=2))
    else:
        print(__doc__)
        sys.exit(2)
