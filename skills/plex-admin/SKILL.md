---
name: plex-admin
description: Manage a Plex Media Server and its Plex Home users through the API. Give a managed or shared user access to specific shows with labels, read and set their content filters, check what they actually see, invite friends, refill playlists, and make posters, backgrounds, season posters and summaries for shows Plex has no metadata for (YouTube downloads, home videos). Triggers on "Plex", "managed user", "kid profile", "parental restriction", "give access to <show>", "what can <user> see", "invite <friend> to Plex", "empty playlist", "Plex poster", "missing artwork", "title card".
---

# Plex admin and artwork

Scripts in `scripts/` use the Python 3.8+ standard library; the artwork steps also need `ffmpeg`/`ffprobe` and
the Lato and DejaVu fonts. Settings come from the environment: `PLEX_URL` (default `http://localhost:32400`),
`PLEX_TOKEN` or `PLEX_TOKEN_FILE` (preferred: keeps it out of shell history; `PLEX_TOKEN` wins if both are set).
Use the **server owner's** token: the plex.tv calls (users, filters, as-user) need it. Get it from Plex Web
(any item > Get Info > View XML: `X-Plex-Token=` in the URL) or `Preferences.xml` (`PlexOnlineToken`), save it
in a mode-600 file. Never print the token. Run scripts from `scripts/`.

`label` and `upload.py` change the server as soon as they run. `set-filters`, `invite` and `playlist-add` only
preview until you add `--confirm`.

## Basics
- Sections: `python3 plex.py sections` (id, type, title).
- Find an item: `python3 plex.py find <section> <title>` prints ratingKey, title, contentRating and labels (exit 1
  when nothing matches).
- Users: `python3 plex.py users` (id, name, restriction profile, admin). It lists Plex Home users; shared
  (non-Home) friends are in `GET https://plex.tv/api/users` (XML).

## Let a user see specific shows (label method)
Filters on different fields combine with AND, so "rating G OR label kid" is impossible. To let a user see a show
above their rating, switch them to a label-only filter and label everything they should see. Before switching
away from a rating filter, label what they can see now as well, or they lose it. `as-user` (step 5) lists those
titles; look up each ratingKey with `find`. Shows added later stay hidden until you label them.
The label name is yours to choose; `kid` below is an example.
1. `python3 plex.py label <section> <ratingKey> kid` for each show. A label PUT replaces all labels; the script
   re-sends the existing ones with the new one, locks the label field (so metadata refreshes keep it), then checks
   the item is found by the label filter: it prints `<title>: labels [...] -> OK` and exits 0, or
   `NOT FOUND by label filter` and exits 1. Plex shows the tag as "Kid", but filters use lowercase `kid`.
2. `python3 plex.py filters <userId> > filters-<userId>.txt` saves the current filters. To restore, pass the saved
   values back with `set-filters` (`filterTelevision` -> `--tv`, `filterMovies` -> `--movies`, `filterMusic` -> `--music`).
3. If `users` shows a preset profile (`little_kid`, `older_kid`, `teen`): the owner sets the user to Custom in Plex
   Web (Settings > Plex Home > user > Restrictions). That clears all filters, so run step 4 straight after.
4. `python3 plex.py set-filters <userId> --tv label=kid --movies "<saved filterMovies>"` previews; add `--confirm` to
   apply. After step 3 every filter is empty, so pass each one you saved (`--music` too) in the same command, or
   that library stays unrestricted. Quote the values. For each type you pass, it replaces that
   type's whole filter (no merge) and prints the filters before and after. Values are comma-separated
   (`contentRating=G,TV-G,TV-Y`); to combine fields, copy the exact format `filters` prints for a user
   who already has two (set one up in Plex Web once); fields combine with AND.
5. Check: `python3 plex.py as-user <userId> <section>` lists the section's top-level titles as that user sees
   them (count on stderr), using their own server token (never printed). An unshared library returns an error;
   the owner account has no entry (it sees everything).

To undo: run `set-filters` with the saved values and `--confirm`. Only the owner can put a preset back, in Plex Web.
There is no command to remove a label; edit the item in Plex Web.

### Gotchas
- **Preset profiles lock the filters:** `set-filters` gets HTTP 422 (code 1999) and no public endpoint clears a
  preset. Hence step 3.
- **Switching to Custom clears all filters,** so the user briefly sees everything. Have the `set-filters` command
  ready and run it straight after the switch, then check with `as-user`.
- The movie preset's rating list is long (US plus regional ratings). Copy it from `filters` before changing anything
  so you can restore it.
- Library access per user (which sections are shared) is separate from filters:
  `GET https://plex.tv/api/servers/<machineId>/shared_servers` (XML). `machineId` comes from `GET /identity`.

## Invite a friend
1. `python3 plex.py sections` for the library ids to share.
2. `python3 plex.py invite friend@example.com --sections 1,2` previews; add `--confirm` to send. Plex emails the
   person, so check the address with the owner first. Downloads are off unless you pass `--downloads`. No content
   filters are set.
3. `python3 plex.py invites` lists invites not accepted yet. A friend shows up in `shared_servers` only after accepting.

plex.tv has its own section ids, different from the library ids on the server. The script converts them.

## Refill an empty playlist
Items removed from a library and added again get new ratingKeys, which can leave a playlist empty.
1. `python3 plex.py playlists` prints each playlist's ratingKey, item count and title. It counts the items, because
   the `leafCount` in `GET /playlists` can be out of date. It lists the playlists of the token's account only.
2. Look up the items with `find`, then `python3 plex.py playlist-add <playlist> <key,key,...>` previews the titles in
   order; add `--confirm` to append them. It prints the playlist afterwards and exits 1 if the count is wrong.
   Smart playlists fill themselves from a filter, so don't add to those (`"smart": true` in `GET /playlists`).
   It doesn't check for duplicates: on a partly filled playlist, add only what is missing.

## Artwork for shows with no metadata
Libraries fed by YouTube downloads or home video get no show or season poster, background or summary; episode
thumbs are 320x240. Find the gaps with `GET /library/sections/<n>/all` (items with no `thumb`, `art` or `summary`)
and `GET /library/metadata/<key>/children` for seasons. WORK below is any scratch folder; give ratingKeys to limit
a run.
Needs `ffmpeg`/`ffprobe` on PATH, Lato Black/Bold/Semibold TTFs (default `/usr/share/fonts/truetype/lato/`,
override with `FONT_DIR`) and DejaVuSans-Bold (contact sheet; override with `LABEL_FONT`).
1. **Config:** copy `shows.example.json` to `shows.json` (or point `SHOWS_JSON` at it). One entry per show,
   keyed by ratingKey: `section`, `lines` (title in capitals, lines of 10 characters or fewer get the large size),
   `tag` (short tagline), `col` (tint) and `acc` (accent for border, rule and badge) as `0xRRGGBB`, `hero`
   (put 0 for now; chosen in step 3), and optional `studio`, `summary` (two sentences) and `footer`
   (e.g. "Web Series"). Every script only works on shows in this file: a ratingKey missing from it is skipped
   without a message.
2. `python3 frames.py WORK <key>` grabs 9 full-size frames spread over all episodes, plus one per season, from
   the server over HTTP. The token-bearing URL goes in a mode-600 list file that is deleted straight after,
   never on the command line.
3. `python3 check.py WORK <key>` lists frames darker than luma 25 and builds `WORK/contact_<key>.jpg`. Look at the
   sheet and set `hero` to the clearest, most characteristic frame (0-8). Some shows are dark by design (neon on
   black): look before deleting. To replace a bad frame, delete it and run `POS=0.6 python3 frames.py WORK <key>` (grabs later in the video), then check again.
4. `python3 gen.py WORK <key>` writes `WORK/out/`: `<key>_poster.jpg` (1000x1500), `<key>_art.jpg` (1920x1080
   mosaic of the 9 frames, no text) and `<key>_s<seasonKey>.jpg` season posters with a year or "SEASON n" badge.
   Look at the results before uploading: title fits, hero isn't blank, colours suit the show.
5. `python3 upload.py WORK <key>` uploads poster and background (an upload becomes the selected image), sets
   summary and studio locked so agent refreshes keep them, uploads season posters, then prints a check line:
   all seasons should read n/n.
Uploading changes what every client shows. For shows that already have artwork, ask before replacing it.

### Artwork gotchas
- ffmpeg can crash (`free(): chunks in smallbin corrupted`) with around 36 inputs plus drawtext in one graph; the
  scripts keep graphs to 9 inputs.
- Titles go through drawtext `textfile=`, so `! : '` need no escaping.
- Very old uploads are 320x240 at source. They look soft but are fine behind the blur.

## Tests
`python3 tests/test_plex.py` (offline, no Plex needed) checks the invite and playlist requests, and that nothing is
sent without `--confirm`.
`bash tests/test_badge.sh` (offline: fake Plex on localhost, needs ffmpeg and Lato) renders a season poster and
checks the badge text stays inside its box.

## Related tools
Kometa (formerly Plex Meta Manager) is the better choice for applying existing posters and overlays across whole
libraries. This skill covers per-user access and making art for shows that have none.
