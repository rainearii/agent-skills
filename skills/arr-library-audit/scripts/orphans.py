"""List files that no torrent client and no Plex library uses, and that have no other hardlink.

  orphans.py --inodes inodes.tsv --under /media/torrents [--map CLIENT=HOST ...] [--no-plex]

inodes.tsv lines are "inode<TAB>links<TAB>size<TAB>path", from the storage host:
  find /media -type f -printf '%i\t%n\t%s\t%p\n'
--map rewrites paths the apps report to host paths (e.g. --map /data=/mnt/media); give one per mount.
Reads Deluge (DELUGE_URL, DELUGE_PASSWORD) and Plex (PLEX_URL, PLEX_TOKEN) read-only; see arr.py.
Output: size<TAB>path, junk-looking files first, videos last (videos may be wanted, not junk). Deletes nothing.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arr  # noqa: E402

VIDEO = ('.mkv', '.mp4', '.avi', '.m4v', '.ts', '.wmv', '.mov')


def remap(p, maps):
    for c, h in maps:
        if p == c or p.startswith(c.rstrip('/') + '/'):
            return h.rstrip('/') + p[len(c.rstrip('/')):]
    return p


def deluge_paths(maps):
    arr.deluge_login()
    st = arr.deluge('core.get_torrents_status', [{}, ['save_path', 'files']])
    return {remap(os.path.join(t['save_path'], f['path']), maps) for t in st.values() for f in t['files']}


def plex_paths(maps):
    out = set()
    for sec in arr.plex('/library/sections')['MediaContainer'].get('Directory', []):
        kind = {'show': 4, 'movie': 1, 'artist': 10, 'photo': 13}.get(sec['type'])
        if kind is None:
            continue
        items = arr.plex(f"/library/sections/{sec['key']}/all?type={kind}")['MediaContainer'].get('Metadata', [])
        for it in items:
            for m in it.get('Media', []):
                for part in m.get('Part', []):
                    out.add(remap(part['file'], maps))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--inodes', required=True)
    ap.add_argument('--under', required=True)
    ap.add_argument('--map', action='append', default=[])
    ap.add_argument('--no-plex', action='store_true')
    a = ap.parse_args()
    maps = [m.split('=', 1) for m in a.map]
    used = deluge_paths(maps)
    if not a.no_plex:
        used |= plex_paths(maps)
    under = a.under.rstrip('/') + '/'
    rows = []
    with open(a.inodes, encoding='utf-8', errors='replace') as f:
        for line in f:
            _, links, size, p = line.rstrip('\n').split('\t', 3)
            if p.startswith(under) and links == '1' and p not in used:
                rows.append((p.lower().endswith(VIDEO), int(size), p))
    for video, size, p in sorted(rows):
        print(f'{size}\t{p}')
    print(f'{len(rows)} files, {sum(r[1] for r in rows) / 1e9:.2f} GB', file=sys.stderr)


if __name__ == '__main__':
    main()
