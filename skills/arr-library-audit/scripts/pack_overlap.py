"""Rank candidate torrents by how many bytes they still need, given the files you already hold.

  pack_overlap.py --have files.tsv [--target NAME_PART] (TORRENT_FILE... | --search QUERY --indexer ID [--save DIR])
  pack_overlap.py --have files.tsv --plan TORRENT_FILE --seed-root DIR > link-plan.sh

files.tsv lines are "size<TAB>path", e.g. from: find /media -type f -printf '%s\t%p\n'
A file counts as held when its basename and byte size match. --search fetches .torrent files through
Prowlarr (needs PROWLARR_URL / PROWLARR_API_KEY, see arr.py); nothing is added to a client. --save DIR also
writes each one as DIR/<infohash>.torrent (mode 600: private-tracker torrents carry your passkey) for --plan.
--target is a case-insensitive substring of a file path in the torrent (S02E05 will not match 2x05).
--plan prints a shell script (review it, run it on the storage host) that hardlinks each held file into
SEED_ROOT/<torrent name>/<path>, refusing to overwrite. Hardlinks need source and target on one filesystem.
"""
import argparse, os, shlex, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from torrent_meta import files  # noqa: E402


def load_have(path):
    have = {}
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            size, p = line.rstrip('\n').split('\t', 1)
            have.setdefault((os.path.basename(p), int(size)), p)
    return have


def score(raw, have, target=None):
    name, ih, fl = files(raw)
    held = [(rel, n) for rel, n in fl if (os.path.basename(rel), n) in have]
    need = sum(n for rel, n in fl) - sum(n for rel, n in held)
    has_target = target is None or any(target.lower() in rel.lower() for rel, _ in fl)
    return dict(name=name, infohash=ih, files=len(fl), held=len(held), need=need, has_target=has_target)


def search(query, indexer):
    import arr
    hits = arr.prowlarr('search?' + urllib.parse.urlencode(
        {'type': 'search', 'indexerIds': indexer, 'query': query, 'limit': 1000}))
    base = urllib.parse.urlsplit(arr.url('PROWLARR'))
    for h in hits:
        u = urllib.parse.urlsplit(h['downloadUrl'])._replace(scheme=base.scheme, netloc=base.netloc).geturl()
        req = urllib.request.Request(u, headers={'X-Api-Key': arr.setting('PROWLARR_API_KEY')})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                yield h['title'], r.read()
        except Exception as e:  # one bad result should not stop the ranking
            print(f'skip {h["title"]}: {e}', file=sys.stderr)


def plan(raw, have, root):
    name, _, fl = files(raw)
    print('#!/bin/sh\nset -e')
    for rel, n in fl:
        src = have.get((os.path.basename(rel), n))
        if src:
            dst = os.path.join(root, name, rel)
            q, d = shlex.quote(src), shlex.quote(dst)
            print(f'test ! -e {d}; mkdir -p {shlex.quote(os.path.dirname(dst))}; ln {q} {d}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--have', required=True)
    ap.add_argument('--target')
    ap.add_argument('--search')
    ap.add_argument('--indexer', type=int)
    ap.add_argument('--save')
    ap.add_argument('--plan')
    ap.add_argument('--seed-root')
    ap.add_argument('torrents', nargs='*')
    a = ap.parse_args()
    have = load_have(a.have)
    if a.plan:
        if not a.seed_root:
            ap.error('--plan needs --seed-root')
        plan(open(a.plan, 'rb').read(), have, a.seed_root)
        return
    if a.search:
        if a.indexer is None:
            ap.error('--search needs --indexer')
        src = search(a.search, a.indexer)
    else:
        src = ((t, open(t, 'rb').read()) for t in a.torrents)
    rows = []
    for label, raw in src:
        r = dict(score(raw, have, a.target), label=label)
        if a.save:
            os.makedirs(a.save, mode=0o700, exist_ok=True)
            fd = os.open(os.path.join(a.save, r['infohash'] + '.torrent'), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(raw)
        rows.append(r)
    rows.sort(key=lambda r: (not r['has_target'], r['need']))
    print('need_GB\theld/files\ttarget\tinfohash\tname')
    for r in rows:
        print(f"{r['need'] / 1e9:.2f}\t{r['held']}/{r['files']}\t{'yes' if r['has_target'] else 'no'}\t"
              f"{r['infohash']}\t{r['name']}")


if __name__ == '__main__':
    main()
