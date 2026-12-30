"""Upload WORK/out to Plex: show poster + art, season posters, and summary/studio (locked) from shows.json.
An uploaded image becomes the selected one. Then verify."""
from common import *
import glob, urllib.parse
w, shows = args()
for key, s in shows.items():
    print(key, "poster", req("POST", f"/library/metadata/{key}/posters", open(f"{w}/out/{key}_poster.jpg", "rb").read()),
          "art", req("POST", f"/library/metadata/{key}/arts", open(f"{w}/out/{key}_art.jpg", "rb").read()))
    q = {"type": 2, "id": key}
    if s.get("summary"): q.update({"summary.value": s["summary"], "summary.locked": 1})
    if s.get("studio"): q.update({"studio.value": s["studio"], "studio.locked": 1})
    if len(q) > 2: print(" meta", req("PUT", f"/library/sections/{s['section']}/all?{urllib.parse.urlencode(q)}"))
    for f in sorted(glob.glob(f"{w}/out/{key}_s*.jpg")):
        st = req("POST", f"/library/metadata/{f.rsplit('_s', 1)[1][:-4]}/posters", open(f, "rb").read())
        if st != 200: print(" season fail", f, st)
    m = get(f"/library/metadata/{key}")["MediaContainer"]["Metadata"][0]
    ss = get(f"/library/metadata/{key}/children")["MediaContainer"]["Metadata"]
    print(f" verify: thumb={bool(m.get('thumb'))} art={bool(m.get('art'))} studio={m.get('studio')!r} "
          f"summary={len(m.get('summary', ''))}ch seasons={sum(1 for x in ss if x.get('thumb'))}/{len(ss)}")
