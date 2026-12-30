"""Build WORK/out: <key>_poster.jpg (1000x1500), <key>_art.jpg (1920x1080 3x3 mosaic),
<key>_s<seasonKey>.jpg (season posters with a year/season badge). Style comes from shows.json:
hero = index of the frames/<key>_<i>.jpg for the show poster, lines = title lines (<=10 chars each
gets the larger size), tag = tagline, col = tint colour, acc = accent (border, rule, badge)."""
from common import *
F = os.environ.get("FONT_DIR", "/usr/share/fonts/truetype/lato").rstrip("/") + "/"
w, shows = args()

def tf(name, text):  # textfile= avoids drawtext escaping (: ' ! etc.)
    p = f"{w}/txt/{name}.txt"; open(p, "w").write(text); return p

def run(a):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *a], capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr[:800])

def poster(src, s, out, key, season=None):
    n = len(s["lines"]); fs = 128 if max(len(l) for l in s["lines"]) <= 10 else 112
    ty = 1500 - (470 if season else 330) - n * fs
    f = (f"[0]split[a][b];[a]scale=1000:1500:force_original_aspect_ratio=increase,crop=1000:1500,setsar=1,gblur=sigma=40,eq=brightness=-0.18:saturation=1.3[bg];"
         f"color=c={s['col']}:s=1000x1500,format=rgba,colorchannelmixer=aa=0.55[tint];[bg][tint]overlay[bg2];"
         f"color=c=black:s=1000x1500,format=rgba,geq=r=0:g=0:b=0:a='255*clip((Y-700)/800,0,1)*0.85'[grad];[bg2][grad]overlay[bg3];"
         f"[b]scale=880:495:force_original_aspect_ratio=increase,crop=880:495,setsar=1,pad=896:511:8:8:color={s['acc']}[hero];"
         f"[bg3][hero]overlay=52:110")
    for i, l in enumerate(s["lines"]):
        f += (f",drawtext=fontfile={F}Lato-Black.ttf:textfile={tf(key + '_l' + str(i), l)}:fontsize={fs}:fontcolor=white"
              f":shadowcolor=black@0.6:shadowx=5:shadowy=5:x=(w-tw)/2:y={ty + i * int(fs * 1.02)}")
    yb = ty + n * int(fs * 1.02) + 20
    f += f",drawbox=x=(iw-160)/2:y={yb}:w=160:h=8:color={s['acc']}:t=fill"
    f += f",drawtext=fontfile={F}Lato-Semibold.ttf:textfile={tf(key + '_tag', s['tag'])}:fontsize=40:fontcolor=white@0.92:x=(w-tw)/2:y={yb + 40}"
    if season:
        # box sized to the text (a fixed 500 px box was narrower than "SEASON 1" at this size)
        f += (f",drawtext=fontfile={F}Lato-Black.ttf:textfile={tf(key + '_s', season)}:fontsize=96:fontcolor=black"
              f":box=1:boxcolor={s['acc']}:boxborderw=28:x=(w-tw)/2:y=1205")
    f += f",drawtext=fontfile={F}Lato-Bold.ttf:textfile={tf(key + '_foot', ' '.join(s['footer'].upper()))}:fontsize=30:fontcolor={s['acc']}:x=(w-tw)/2:y=1420" if s.get("footer") else ""
    run(["-i", src, "-filter_complex", f, "-frames:v", "1", "-q:v", "2", out])

def art(key, out):
    ins, f = [], ""
    for i in range(9):
        ins += ["-i", f"{w}/frames/{key}_{i}.jpg"]
        f += f"[{i}]scale=640:360:force_original_aspect_ratio=increase,crop=640:360,setsar=1[v{i}];"
    f += "".join(f"[v{i}]" for i in range(9)) + "xstack=inputs=9:grid=3x3,eq=brightness=-0.12:saturation=1.1,vignette=PI/4"
    run([*ins, "-filter_complex", f, "-frames:v", "1", "-q:v", "2", out])

for key, s in shows.items():
    poster(f"{w}/frames/{key}_{s['hero']}.jpg", s, f"{w}/out/{key}_poster.jpg", key)
    art(key, f"{w}/out/{key}_art.jpg")
    for se in get(f"/library/metadata/{key}/children")["MediaContainer"]["Metadata"]:
        sf = f"{w}/sframes/{se['ratingKey']}.jpg"
        if not os.path.exists(sf): print("missing season frame, run frames.py", sf); continue
        lab = se["title"].replace("Season ", "")
        poster(sf, s, f"{w}/out/{key}_s{se['ratingKey']}.jpg", key, season=("SEASON " + lab) if len(lab) < 4 else lab)
    print("gen ok", key)
