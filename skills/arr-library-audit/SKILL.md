---
name: arr-library-audit
description: Audit a Sonarr/Radarr + Deluge + Plex media stack. Find series with missing episodes, pick the season pack that needs the fewest new bytes given files you already hold and seed it from hardlinks, find torrents the arrs don't track, find files on disk that no torrent and no Plex library uses, import what is worth keeping, clear stuck Sonarr queue rows and delete junk only after approval. Triggers on "missing episodes", "which pack should I grab", "untracked torrents", "orphan files", "Deluge cleanup", "recover disk space", "import into Sonarr/Radarr", "Sonarr queue stuck", "import blocked".
---

# Arr library audit (Sonarr / Radarr / Deluge / Plex)

Scripts in `scripts/` use only the Python 3.8+ standard library. Settings come from environment variables
(see `scripts/arr.py`): `SONARR_URL` and `SONARR_API_KEY` (or `SONARR_API_KEY_FILE`); the same for RADARR and
PROWLARR; `DELUGE_URL` and `DELUGE_PASSWORD` (or `_FILE`); `PLEX_URL` and `PLEX_TOKEN` (or `_FILE`). URLs default
to localhost with each app's usual port. Prefer the `_FILE` form so keys stay out of shell history. Never print a key.
For one-off calls from Python: `cd scripts; python3 -c "import arr; arr.deluge_login(); print(...)"`
(Deluge needs `deluge_login()` once per process). `python3 scripts/arr.py get sonarr ROUTE` prints any GET.

## Before you start
- Write down the path mapping. Each app sees the same disk under a different prefix, for example
  Deluge `/data/X` = Sonarr `/data/torrents/X` = storage host `/mnt/media/torrents/X`. Every script that
  compares paths takes `--map APP_PREFIX=HOST_PREFIX`.
- Check that the arrs import with hardlinks (Settings > Media Management > Use Hardlinks instead of Copy).
  Then a library file and its torrent share an inode, and **a file with link count 1 is used by nothing else.**
- Listings of the disk come from the storage host, where `find` is fast:
  `find /mnt/media -type f -printf '%i\t%n\t%s\t%p\n' > inodes.tsv` (inode, links, size, path).
  `cut -f3,4 inodes.tsv > files.tsv` gives the size/path list `pack_overlap.py` wants.

## Hard rules
- Nothing is deleted without the user's explicit OK on a list showing each item's size (and, for torrents,
  ratio and seed time).
- Delete only from a saved path list, and re-check existence and link count right before each `rm`.
- Never deselect files inside a private-tracker torrent; it hurts your ratio standing. Pick a different pack instead.
- Removing a whole series from Sonarr is its own decision: count what would go, then ask.
- Ask before grabbing a download, importing over an existing file, or changing an app's settings.
- An import is done when the episode or movie has a file, not when the command says "completed".

## 1. Series missing episodes
`python3 scripts/arr.py missing` prints missing count, title and the aired, monitored episodes without a file
(first 20 per series).
Searches are not free: an anime series can send 5-15 indexer queries for one search, and Sonarr pauses an indexer
that hits its hourly limit. Search one season at a time.
Before downloading anything, look for the episode in what you already have: torrent client files and loose
files on disk (Sonarr's `GET parse?title=` names a release; it can return null).

## 2. Choose the pack that needs the fewest new bytes
`python3 scripts/pack_overlap.py --have files.tsv --target S03E07 --search "Show Name" --indexer N`
fetches each result's .torrent through Prowlarr into memory and ranks them by bytes still needed, packs
containing the target first (`--target` is a substring of a file name in the torrent, so `S03E07` misses
`3x07`). A file counts as held when basename and size match. Add `--save torrents/` to keep each result as
`torrents/<infohash>.torrent` (mode 600; private-tracker torrents carry your passkey) for the next step. You can
also rank local `.torrent` files instead of searching.

To seed the chosen pack from what you hold:
1. `pack_overlap.py --have files.tsv --plan torrents/<infohash>.torrent --seed-root /mnt/media/torrents/complete > link.sh`
2. Read `link.sh`, then run it on the storage host. It hardlinks each held file into
   `<seed-root>/<torrent name>/...` and stops at the first target that already exists (links made before
   that stay; check them before re-running).
3. Add the torrent to Deluge **paused** with its download location set to the seed root (as Deluge sees it),
   set the arr's label, force a recheck, then resume. Only the missing pieces download.
4. When it finishes the arr imports it. Check that the episode now has a file, then clear stale queue rows
   (remove from client: no, blocklist: no).

Replacing a whole season: build the "have" list from **all** torrents, paused and errored ones included (their
partial data sits in the incomplete folder). If a paused torrent already is a candidate pack (same name or info
hash), resume it instead of adding it again. List the torrents the new pack makes redundant, with sizes, ratio,
seed time and link counts, so the user can approve removing them in the same question, and remove them only after
the new files are imported. If quality profiles forbid upgrades the arr rejects a replacement: grab it with
`POST release {guid, indexerId}`, then import over the old file (the old file then survives only through the
torrent's hardlink). Deluge reports `progress` in percent (0.46 means 0.46%).

## 3. Torrents the arrs don't track
`arr.deluge('core.get_torrents_status', [{}, ['name','label','files','save_path','total_size','ratio','seeding_time']])`.
For each file: a library hardlink (same inode as a file in a library folder) means tracked. Otherwise parse it
with the arr and sort into: missing episode (import candidate), already have (duplicate of another release:
compare quality, ratio and seed time), unmonitored, or not parsed. Extras (samples, nfo, subs) follow their torrent.
Suggested policy: import when it completes a series or you hold all its data; add and import orphan movies;
offer the rest for deletion.

## 4. Files nothing uses
`python3 scripts/orphans.py --inodes inodes.tsv --under /mnt/media/torrents --map /data=/mnt/media/torrents --map /media=/mnt/media`
(one `--map` per prefix: Deluge and Plex usually see the disk under different paths) prints `size<TAB>path` for files under the folder that have one link and appear in neither Deluge nor Plex, junk first and videos
last (videos may be movies you want; offer them to Radarr). Common junk: stray `.torrent` files, NAS metadata
folders (`@eaDir` on Synology), nfo/jpg, old copies in the incomplete folder. `--no-plex` skips Plex.

## 5. Import
`python3 scripts/manual_import.py sonarr|radarr PATH...` shows what the arr would import and why it rejects
the rest. PATHs are as the arr sees them (its own prefix, not the host's). Add `--confirm` to submit; it waits
for the command and then re-reads every target, printing "submitted N, imported M" (exit 1 if they differ). A
target counts only if its file id changed, so importing over an existing file is checked too. The default
`--mode copy` hardlinks so the torrent keeps seeding; use `--mode move` for files no client uses. Pass file
paths, not a large download folder (that can time out). For a season pack, pass the pack's own folder: Sonarr
marks files `seasonPack` only when it scans that folder, and custom formats such as "Season Pack" score on it.
- Rejected files (not an upgrade, sample, ...) are listed as REJECT and skipped. `--force` submits them anyway,
  like ticking them in the arr's Manual Import screen; ask first, since it can replace a better-scored file.
  Files with no matching series/episode or movie are never sent.
- Radarr: add the movie first (`movie/lookup?term=`, then `POST movie` with quality profile, root folder,
  monitored). Call `manualimport` without `movieId`; with it Radarr returns the movie's existing file.
- One file holding two episodes, or a name the parser gets wrong: take the ids from
  `python3 scripts/arr.py get sonarr 'episode?seriesId=<id>'`, then
  `manual_import.py sonarr FILE --episode-ids 101,102` previews; add `--confirm` to import. One file per run, so a
  mapped file may lose its season pack score. FILE is the torrent's copy, also when one of its episodes already has
  a file: the import replaces that file, so ask first. It prints the episodes it mapped; check the
  video itself first (title cards, runtime). Cartoons are often numbered per full episode in a pack and per segment
  in Sonarr, so file E02 can be S01E03 and S01E04. While you map a pack by hand, move it to another
  Deluge label so Sonarr doesn't import it with the wrong numbers: `arr.deluge('label.add', ['manual'])` once, then
  `arr.deluge('label.set_torrent', [hash, 'manual'])`. Its queue rows go away, and it can keep that label.
- Call `manualimport` without `seriesId`; with it Sonarr returns the existing library file.
- Sonarr can report the command as "failed" after the files did import. Go by the script's "imported M" line.
  If M is lower than N, read Sonarr's log before trying the NOT IMPORTED files again.
- For Plex to show both halves of a double episode the file must be named `S01E01-E02`, not `S01E01-02`: set
  Multi Episode Style to Prefixed Range (Sonarr Settings > Media Management; it applies to every series, so ask
  first), then rename that series from its page.
- A single episode split into several files can't be imported.
- A WEB-DL grabbed before the film's digital release may be a different film. Compare the file's runtime
  (`mediaInfo.runTime`) with the movie's.

## 6. Sonarr queue rows that won't clear
`python3 scripts/arr.py get sonarr 'queue?pageSize=500'`. A pack has one row per episode, so group rows by
`downloadId` first, then read `trackedDownloadState` and `statusMessages`.
- **"One or more episodes expected in this release were not imported or missing":** compare the pack's files with
  `GET episode?seriesId=`. The `hasFile` inside a queue row can be wrong. Either the pack has fewer episodes than
  Sonarr expects or one file holds two episodes (map it, section 5). Report episodes the pack lacks as still missing.
- **"Episode has a TBA title and recently aired":** `arr.sonarr('command', {'name': 'RefreshSeries', 'seriesId': N}, 'POST')`
  usually fetches the title, then the same call with `{'name': 'ProcessMonitoredDownloads'}` imports it.
- Clear rows only once every episode the pack holds has a file, and ask first. This keeps the torrent seeding:
  `cd scripts; python3 -c "import arr; arr.sonarr('queue/bulk?removeFromClient=false&blocklist=false&skipRedownload=true&changeCategory=false', {'ids': [1, 2]}, 'DELETE')"`
  with the rows' `id` values. Look again after a few minutes: a row that returns still has a cause.

## 7. Delete (after approval only)
- Torrent and data: `arr.deluge('core.remove_torrent', [hash, True])`, then check the paths are gone.
- Loose files: keep only the approved lines of the orphans output, then `cut -f2 orphans-approved.tsv > approved.txt`
  (one path per line) and on the storage host
  `while IFS= read -r p; do [ -f "$p" ] && [ "$(stat -c %h "$p")" = 1 ] && rm -f -- "$p"; done < approved.txt`.
  Then remove metadata folders left empty: `find /mnt/media/torrents -depth -type d -name '@eaDir' -empty -delete`.

## 8. Report
Space freed = deleted torrent data + deleted loose files, minus new downloads (hardlink imports cost nothing).
Series completed = series whose missing count went from above 0 to 0; save `GET series` before you start to compare.

## Tests
`python3 tests/test_manual_import.py` (offline, fake arr): rejects skipped unless `--force`, no-target files never
sent, release type passed through, `--episode-ids` mapping and its refusals, import verified.

## Related tools
For unattended queue and stalled-download cleanup use Cleanuparr. For quality profiles use Recyclarr.
This skill is for the one-off audit those tools don't do: pack overlap, hardlink seeding and link-count orphans.
