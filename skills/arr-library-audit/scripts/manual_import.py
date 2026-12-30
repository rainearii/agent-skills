"""Import files into Sonarr or Radarr, and check the files really arrived.

  manual_import.py sonarr|radarr PATH... [--mode copy|move] [--force] [--episode-ids ID,ID] [--confirm]

Without --confirm it only lists what the app would import and why it rejects the rest.
With --confirm it submits one ManualImport command, waits for it, then re-reads every episode or
movie and reports submitted vs imported: the command's own status is not proof either way. A target counts as
imported only when its file id changed, so importing over an existing file is checked too.
Files the app rejects (not an upgrade, sample, ...) are skipped unless --force, which submits them anyway, like
ticking them in the app's own Manual Import screen; a file with no matching series/episode or movie is never sent.
Pass file paths (as the app sees them), not a big download folder; a huge folder can time out. For a season pack
pass the pack's own folder: Sonarr only marks files seasonPack (custom formats score on it) when it scans the folder.
--episode-ids maps ONE Sonarr file to the episodes you name (ids from GET episode?seriesId=), for double episodes
and names the parser gets wrong. It replaces Sonarr's own mapping; rejections still need --force.
--mode copy hardlinks when the app allows it, so a torrent keeps seeding; move is for files no client uses.
"""
import argparse, os, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arr  # noqa: E402


def candidates(app, paths):
    call = getattr(arr, app)
    for p in paths:
        q = {'folder': p, 'filterExistingFiles': 'true'}
        for it in call('manualimport?' + urllib.parse.urlencode(q)) or []:
            yield it


def to_file(app, it):
    f = {'path': it['path'], 'quality': it['quality'], 'languages': it.get('languages', []),
         'releaseGroup': it.get('releaseGroup', ''), 'downloadId': it.get('downloadId', '')}
    if it.get('releaseType'):  # Sonarr: seasonPack only when the pack's folder was scanned; feeds custom formats
        f['releaseType'] = it['releaseType']
    if app == 'sonarr':
        f.update(seriesId=it['series']['id'], episodeIds=[e['id'] for e in it['episodes']])
    else:
        f.update(movieId=it['movie']['id'])
    return f


def target_ok(app, it):
    return bool(it.get('episodes') and it.get('series')) if app == 'sonarr' else bool(it.get('movie'))


def map_episodes(items, ids):
    """Point the single candidate at the given episode ids (all from one series)."""
    if len(items) != 1:
        sys.exit(f'--episode-ids needs exactly one file, got {len(items)}')
    eps = [arr.sonarr(f'episode/{i}') for i in ids]
    if len({e['seriesId'] for e in eps}) != 1:
        sys.exit('--episode-ids: the episodes belong to different series')
    print('MAP\t' + ', '.join(f"S{e['seasonNumber']:02}E{e['episodeNumber']:02} {e['title']}" for e in eps))
    items[0].update(series={'id': eps[0]['seriesId']}, episodes=eps)


def file_ids(app, f):
    """Current file id per target (0 = no file). Compared before/after, so importing over an existing
    file only counts when the file id changed."""
    if app == 'sonarr':
        return [arr.sonarr(f'episode/{e}').get('episodeFileId', 0) for e in f['episodeIds']]
    m = arr.radarr(f"movie/{f['movieId']}")
    return [(m.get('movieFile') or {}).get('id', 0)]


def landed(before, after):
    return all(a and a != b for b, a in zip(before, after))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('app', choices=['sonarr', 'radarr'])
    ap.add_argument('paths', nargs='+')
    ap.add_argument('--mode', choices=['copy', 'move'], default='copy')
    ap.add_argument('--force', action='store_true', help='also submit files the app rejects')
    ap.add_argument('--episode-ids', type=lambda s: [int(i) for i in s.split(',')], help='sonarr, one file only')
    ap.add_argument('--confirm', action='store_true')
    a = ap.parse_args()
    if a.episode_ids and a.app != 'sonarr':
        ap.error('--episode-ids is for sonarr')
    items = list(candidates(a.app, a.paths))
    if a.episode_ids:
        map_episodes(items, a.episode_ids)
    good = []
    for it in items:
        why = '; '.join(r.get('reason', str(r)) for r in it.get('rejections', []))
        if not target_ok(a.app, it):
            print(f"REJECT\t{it['path']}\t{why or 'no matching series/episode or movie'}")
        elif why and a.force:
            good.append(to_file(a.app, it))
            print(f"FORCE\t{it['path']}\t{why}")
        elif why:
            print(f"REJECT\t{it['path']}\t{why} (--force imports it anyway)")
        else:
            good.append(to_file(a.app, it))
            print(f"OK\t{it['path']}")
    if not good:
        sys.exit('nothing importable')
    if not a.confirm:
        print(f'{len(good)} importable; re-run with --confirm to import')
        return
    call = getattr(arr, a.app)
    before = [file_ids(a.app, f) for f in good]
    cmd = call('command', {'name': 'ManualImport', 'importMode': a.mode, 'files': good}, 'POST')
    for _ in range(120):
        st = call(f"command/{cmd['id']}")
        if st['status'] in ('completed', 'failed', 'aborted', 'cancelled'):
            break
        time.sleep(5)
    print(f"command {cmd['id']}: {st['status']}")
    ok = [f for f, b in zip(good, before) if landed(b, file_ids(a.app, f))]
    for f in good:
        print(f"{'IMPORTED' if f in ok else 'NOT IMPORTED'}\t{f['path']}")
    print(f'submitted {len(good)}, imported {len(ok)}')
    sys.exit(0 if len(ok) == len(good) else 1)


if __name__ == '__main__':
    main()
