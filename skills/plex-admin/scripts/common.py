"""Shared helpers. Settings from the environment:
  PLEX_URL (default http://localhost:32400), PLEX_TOKEN or PLEX_TOKEN_FILE, SHOWS_JSON (default ./shows.json).
The token is never printed or put on a command line."""
import json, os, subprocess, urllib.request, sys


def _token():
    if os.environ.get("PLEX_TOKEN"):
        return os.environ["PLEX_TOKEN"].strip()
    if os.environ.get("PLEX_TOKEN_FILE"):
        return open(os.path.expanduser(os.environ["PLEX_TOKEN_FILE"])).read().strip()
    sys.exit("set PLEX_TOKEN or PLEX_TOKEN_FILE")


T = _token()
B = os.environ.get("PLEX_URL", "http://localhost:32400").rstrip("/")
HDR = {"X-Plex-Token": T, "Accept": "application/json",
       "X-Plex-Client-Identifier": "plex-admin-skill", "X-Plex-Product": "plex-admin-skill"}


def get(p, base=None, token=None):
    h = dict(HDR, **({"X-Plex-Token": token} if token else {}))
    return json.loads(urllib.request.urlopen(urllib.request.Request((base or B) + p, headers=h), timeout=120).read())


def req(method, p, data=None, base=None, json_body=None):
    h = dict(HDR)
    if json_body is not None:
        data, h["Content-Type"] = json.dumps(json_body).encode(), "application/json"
    return urllib.request.urlopen(urllib.request.Request((base or B) + p, data=data, method=method, headers=h),
                                  timeout=120).status


def config(keys=None):
    cfg = json.load(open(os.environ.get("SHOWS_JSON", "shows.json")))
    return {k: v for k, v in cfg.items() if not k.startswith("_") and (not keys or k in keys)}


def args():
    """argv: WORKDIR [ratingKey ...]"""
    if len(sys.argv) < 2: sys.exit("usage: script.py WORKDIR [ratingKey ...]")
    w = os.path.abspath(sys.argv[1])
    for d in ("frames", "sframes", "out", "txt"): os.makedirs(f"{w}/{d}", exist_ok=True)
    return w, config(sys.argv[2:])


def grab(ep, out, pos=None):
    """Full-res frame from the episode video. Plex's own thumbs are only 320x240.
    The URL (with token) goes in a 600-mode concat list, not argv, and is deleted straight after."""
    if os.path.exists(out): return
    pos = float(pos or os.environ.get("POS", "0.35"))
    part = ep["Media"][0]["Part"][0]; dur = ep.get("duration", 60000) / 1000
    lst = out + ".src.txt"; old = os.umask(0o077)
    try:
        open(lst, "w").write(f"file '{B}{part['key']}?X-Plex-Token={T}'\n")
    finally:
        os.umask(old)
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-protocol_whitelist", "file,http,https,tcp,tls", "-f", "concat",
                            "-safe", "0", "-ss", str(max(5, dur * pos)), "-i", lst, "-frames:v", "1", "-q:v", "2", out],
                           capture_output=True, text=True, timeout=180)
        if r.returncode: print("grab failed", out, r.stderr.replace(T, "***")[:200])
    finally:
        os.remove(lst)
