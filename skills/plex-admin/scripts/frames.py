"""Grab 9 frames per show (spread across all episodes) into WORK/frames/<key>_<i>.jpg
and one frame per season (middle episode) into WORK/sframes/<seasonKey>.jpg.
Existing files are kept: delete a bad one and rerun (POS=0.6 grabs later in the video)."""
from common import *
w, shows = args()
for k in shows:
    eps = get(f"/library/metadata/{k}/allLeaves")["MediaContainer"]["Metadata"]
    for i in range(9):
        grab(eps[int(i * (len(eps) - 1) / 8)], f"{w}/frames/{k}_{i}.jpg")
    for se in get(f"/library/metadata/{k}/children")["MediaContainer"]["Metadata"]:
        se_eps = get(f"/library/metadata/{se['ratingKey']}/children")["MediaContainer"]["Metadata"]
        grab(se_eps[len(se_eps) // 2], f"{w}/sframes/{se['ratingKey']}.jpg")
    print("frames ok", k, len(eps), "episodes")
