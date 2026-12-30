"""Find dark/blank frames (mean luma < 25) and build WORK/contact_<key>.jpg sheets to eyeball.
Some shows are dark by nature (neon on black), so look before deleting."""
from common import *
import glob
w, shows = args()
LABEL_FONT = os.environ.get("LABEL_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
for f in sorted(glob.glob(f"{w}/frames/*.jpg") + glob.glob(f"{w}/sframes/*.jpg")):
    y = subprocess.run(["ffprobe", "-v", "error", "-f", "lavfi", "-i", f"movie={f},signalstats", "-show_entries",
                        "frame_tags=lavfi.signalstats.YAVG", "-of", "csv=p=0"], capture_output=True, text=True).stdout.strip()
    if y and float(y) < 25: print("DARK", f, y)
# one row per show; ffmpeg crashes (heap corruption) with ~36 inputs in one graph, so keep to 9
for k in shows:
    ins, f = [], ""
    for i in range(9):
        ins += ["-i", f"{w}/frames/{k}_{i}.jpg"]
        f += f"[{i}]scale=320:180,setsar=1,drawtext=fontfile={LABEL_FONT}:text={i}:fontsize=28:fontcolor=yellow:x=6:y=6[v{i}];"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex",
                    f + "".join(f"[v{i}]" for i in range(9)) + "xstack=inputs=9:grid=3x3", f"{w}/contact_{k}.jpg"])
    print("sheet", f"{w}/contact_{k}.jpg")
