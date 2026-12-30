#!/usr/bin/env bash
# gen.py season badge: the text must sit inside its accent box (a fixed-width box once let "SEASON 1" spill out).
# Renders one season poster offline (fake Plex on localhost) from a plain white frame, then checks the row through
# the badge text: every dark text pixel lies between the first and last accent-coloured pixel. Needs ffmpeg + Lato.
set -euo pipefail
D=$(cd "$(dirname "$0")/../scripts" && pwd)
T=$(mktemp -d); trap 'kill ${P:-} 2>/dev/null; rm -rf "$T"' EXIT
mkdir -p "$T/w/frames" "$T/w/sframes"
for i in 0 1 2 3 4 5 6 7 8; do ffmpeg -v error -f lavfi -i color=white:s=640x360 -frames:v 1 "$T/w/frames/1_$i.jpg"; done
cp "$T/w/frames/1_0.jpg" "$T/w/sframes/9.jpg"
cat > "$T/shows.json" <<J
{"1": {"section": 1, "hero": 0, "lines": ["TEST"], "tag": "t", "col": "0xFFFFFF", "acc": "0xFFD54F"}}
J
cat > "$T/fake.py" <<'P'
import http.server, json, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        b = json.dumps({"MediaContainer": {"Metadata": [{"ratingKey": "9", "title": "Season 12"}]}}).encode()
        s.send_response(200); s.send_header("Content-Type", "application/json"); s.end_headers(); s.wfile.write(b)
    def log_message(s, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), H); print(srv.server_port, flush=True); srv.serve_forever()
P
python3 -I "$T/fake.py" > "$T/port" & P=$!
for _ in $(seq 50); do [ -s "$T/port" ] && break; sleep 0.1; done
PLEX_URL="http://127.0.0.1:$(cat "$T/port")" PLEX_TOKEN=x SHOWS_JSON="$T/shows.json" python3 "$D/gen.py" "$T/w" 1 >/dev/null
ffmpeg -v error -i "$T/w/out/1_s9.jpg" -vf crop=1000:2:0:1262 -f rawvideo -pix_fmt rgb24 "$T/row.rgb"
python3 - "$T/row.rgb" <<'P'
import sys
b = open(sys.argv[1], "rb").read()[:3000]; px = [b[i:i + 3] for i in range(0, len(b), 3)]
acc = [x for x, (r, g, bl) in enumerate(px) if r > 200 and g > 170 and bl < 140]
txt = [x for x, (r, g, bl) in enumerate(px) if r + g + bl < 90]
if not acc or not txt: sys.exit(f"FAIL: no badge found (accent {len(acc)}, text {len(txt)})")
out = [x for x in txt if x < acc[0] or x > acc[-1]]
if out: sys.exit(f"FAIL: badge text outside its box at x={out[0]}..{out[-1]} (box {acc[0]}..{acc[-1]})")
print(f"PASS badge text {txt[0]}..{txt[-1]} inside box {acc[0]}..{acc[-1]}")
P
