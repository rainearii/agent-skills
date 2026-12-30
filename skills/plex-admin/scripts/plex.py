"""Plex Home and sharing helpers (settings as in common.py).

  plex.py sections                           library sections: id, type, title
  plex.py find SECTION TITLE                 ratingKey, title, contentRating, labels of matching items
  plex.py users                              home users: id, name, restriction profile, admin
  plex.py label SECTION RATINGKEY LABEL      add a label, keeping the item's other labels
  plex.py filters USERID                     show a user's content filters
  plex.py set-filters USERID [--tv F] [--movies F] [--music F] --confirm
  plex.py as-user USERID SECTION             list a section as that user sees it
  plex.py invites                            pending invites: id, email or username, date
  plex.py invite EMAIL --sections 1,2 [--downloads] --confirm
                                             share libraries with a friend (ids as printed by "sections")
  plex.py playlists                          playlists: ratingKey, items actually in it, title
  plex.py playlist-add PLAYLIST KEY[,KEY...] --confirm
                                             append items to a playlist, in the order given

Filters look like "label=kid" or "contentRating=G,TV-G". Fields combine with AND.
"""
import argparse, sys, urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from common import B, HDR, T, get, req

TV = "https://plex.tv"
TYPES = {"movie": 1, "show": 2, "season": 3, "episode": 4, "artist": 8, "album": 9}


def sections():
    for d in get("/library/sections")["MediaContainer"].get("Directory", []):
        print(f"{d['key']}\t{d['type']}\t{d['title']}")


def find(section, title):
    q = urllib.parse.urlencode({"title": title})
    found = get(f"/library/sections/{section}/all?{q}")["MediaContainer"].get("Metadata", [])
    for m in found:
        labels = ",".join(l["tag"] for l in m.get("Label", []))
        print(f"{m['ratingKey']}\t{m['title']}\t{m.get('contentRating', '-')}\t{labels or '-'}")
    if not found:
        sys.exit(f"no item in section {section} matches {title!r}")


def users():
    for u in get("/api/v2/home/users", base=TV)["users"]:
        print(f"{u['id']}\t{u['title']}\t{u.get('restrictionProfile') or '-'}\t{'admin' if u.get('admin') else ''}")


def label(section, key, name):
    m = get(f"/library/metadata/{key}")["MediaContainer"]["Metadata"][0]
    have = [l["tag"] for l in m.get("Label", [])]
    q = {"type": TYPES[m["type"]], "id": key, "label.locked": 1}
    if name.lower() in (h.lower() for h in have):
        print("already labelled:", m["title"])
    else:
        for i, t in enumerate(have + [name]):
            q[f"label[{i}].tag.tag"] = t
        req("PUT", f"/library/sections/{section}/all?{urllib.parse.urlencode(q)}")
        have = have + [name]
    found = get(f"/library/sections/{section}/all?type={q['type']}&label={urllib.parse.quote(name.lower())}")
    ok = any(x["ratingKey"] == str(key) for x in found["MediaContainer"].get("Metadata", []))
    print(f"{m['title']}: labels {have} -> {'OK' if ok else 'NOT FOUND by label filter'}")
    sys.exit(0 if ok else 1)


def filters(uid):
    s = get(f"/api/v2/sharing_settings?invitedId={uid}", base=TV)
    for k, v in sorted(s.get("settings", s).items()):
        if k.startswith("filter"):
            print(f"{k}\t{urllib.parse.unquote(v or '')}")


def set_filters(uid, a):
    new = {k: v for k, v in (("filterTelevision", a.tv), ("filterMovies", a.movies), ("filterMusic", a.music)) if v is not None}
    print("current:"); filters(uid)
    if not a.confirm:
        print("would set:", new, "\nre-run with --confirm"); return
    try:
        st = req("POST", "/api/v2/sharing_settings", base=TV, json_body={"invitedId": int(uid), "settings": new})
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read()[:200]!r} (422 usually means a preset restriction profile; see SKILL.md)")
    print("HTTP", st, "\nnow:"); filters(uid)


def machine_id():
    return get("/identity")["MediaContainer"]["machineIdentifier"]


def tv_xml(path):
    r = urllib.request.Request(TV + path, headers={"X-Plex-Token": T})
    return ET.fromstring(urllib.request.urlopen(r, timeout=60).read())


def as_user(uid, section):
    xml = tv_xml(f"/api/servers/{machine_id()}/shared_servers")
    tok = next((s.get("accessToken") for s in xml.iter("SharedServer") if s.get("userID") == str(uid)), None)
    if not tok:
        sys.exit("no shared-server entry for that user (the owner account sees everything)")
    try:
        items = get(f"/library/sections/{section}/all", token=tok)["MediaContainer"].get("Metadata", [])
    except urllib.error.HTTPError as e:
        sys.exit(f"section not shared with this user (HTTP {e.code})")
    for it in items:
        print(it["title"])
    print(f"{len(items)} items", file=sys.stderr)


def invites():
    for i in tv_xml("/api/invites/requested").iter("Invite"):
        print(f"{i.get('id')}\t{i.get('email') or i.get('username')}\t{i.get('createdAt')}")


def invite(email, keys, downloads, confirm):
    mid = machine_id()
    # plex.tv has its own section ids; match them to the server's library keys
    have = {s.get("key"): s for s in tv_xml(f"/api/servers/{mid}").iter("Section")}
    keys = [k.strip() for k in keys.split(",")]
    if any(k not in have for k in keys):
        sys.exit(f"unknown section in {keys}; this server has {sorted(have)}")
    print(f"{'inviting' if confirm else 'would invite'} {email} to {', '.join(have[k].get('title') for k in keys)}, "
          f"downloads {'on' if downloads else 'off'}")
    if not confirm:
        print("re-run with --confirm"); return
    body = {"server_id": mid,
            "shared_server": {"library_section_ids": [int(have[k].get("id")) for k in keys], "invited_email": email},
            "sharing_settings": {"allowSync": "1" if downloads else "0", "allowCameraUpload": "0", "allowChannels": "0",
                                 "filterMovies": "", "filterTelevision": "", "filterMusic": ""}}
    try:
        print("HTTP", req("POST", f"/api/servers/{mid}/shared_servers", base=TV, json_body=body))
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read()[:200]!r}")
    print("pending invites:"); invites()


def playlist_items(key):
    return get(f"/playlists/{key}/items")["MediaContainer"].get("Metadata", [])


def playlists():
    for p in get("/playlists")["MediaContainer"].get("Metadata", []):
        # the leafCount in this list can be stale, so count the items themselves
        print(f"{p['ratingKey']}\t{len(playlist_items(p['ratingKey']))}\t{p['title']}")


def playlist_add(playlist, keys, confirm):
    keys = [k.strip() for k in keys.split(",")]
    for k in keys:
        print(f"{k}\t{get(f'/library/metadata/{k}')['MediaContainer']['Metadata'][0]['title']}")
    before = len(playlist_items(playlist))
    if not confirm:
        print(f"would add {len(keys)} to the {before} in playlist {playlist}\nre-run with --confirm"); return
    uri = f"server://{machine_id()}/com.plexapp.plugins.library/library/metadata/{','.join(keys)}"
    req("PUT", f"/playlists/{playlist}/items?{urllib.parse.urlencode({'uri': uri})}")
    now = playlist_items(playlist)
    print(f"{before} -> {len(now)} items:")
    for m in now: print(f"  {m['title']}")
    sys.exit(0 if len(now) == before + len(keys) else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for c in ("sections", "users", "invites", "playlists"): sp.add_parser(c)
    p = sp.add_parser("find"); p.add_argument("section"); p.add_argument("title")
    p = sp.add_parser("label"); p.add_argument("section"); p.add_argument("key"); p.add_argument("label")
    p = sp.add_parser("filters"); p.add_argument("uid")
    p = sp.add_parser("set-filters"); p.add_argument("uid")
    for f in ("tv", "movies", "music"): p.add_argument("--" + f)
    p.add_argument("--confirm", action="store_true")
    p = sp.add_parser("as-user"); p.add_argument("uid"); p.add_argument("section")
    p = sp.add_parser("invite"); p.add_argument("email"); p.add_argument("--sections", required=True)
    p.add_argument("--downloads", action="store_true"); p.add_argument("--confirm", action="store_true")
    p = sp.add_parser("playlist-add"); p.add_argument("playlist"); p.add_argument("keys")
    p.add_argument("--confirm", action="store_true")
    a = ap.parse_args()
    {"sections": sections, "find": lambda: find(a.section, a.title), "users": lambda: users(), "label": lambda: label(a.section, a.key, a.label), "filters": lambda: filters(a.uid),
     "set-filters": lambda: set_filters(a.uid, a), "as-user": lambda: as_user(a.uid, a.section),
     "invites": invites, "invite": lambda: invite(a.email, a.sections, a.downloads, a.confirm),
     "playlists": playlists, "playlist-add": lambda: playlist_add(a.playlist, a.keys, a.confirm)}[a.cmd]()


if __name__ == "__main__":
    main()
