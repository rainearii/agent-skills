---
name: renpy-replay-gallery
description: "Build, extend, or repair scene replay galleries in local Ren'Py games: native Replay registrations, mod scenes, existing in-game replay menus, main-menu entry points, replay state isolation and version-specific validation. Use for modifying games you have installed, not for finding downloads or writing story content."
---

# Ren'Py Replay Gallery

Create a gallery that launches real scene entry points, initializes their dependencies, and returns without changing the active playthrough. Reuse existing replay machinery when available. Keep the user's requested scene scope and menu locations.

## Inspect before choosing the implementation

- Locate the actual installation and its local instructions. Detect the bundled Ren'Py/Python version; do not assume the newest SDK can run an older game.
- Distinguish image/animation galleries from scripted scene replay. Trace existing entry menus, replay registration, scene calls, and completion/time-advance paths. An existing in-game menu (for example a "memories" screen) may already be the native scene replay interface.
- Inspect mod overrides and init priorities as well as base screens. Patch the screen that actually wins at runtime, and retain an appropriate base-game fallback when needed.
- Start structural discovery from the skill folder: `python3 scripts/inspect_replays.py GAME_DIRECTORY --output replay-inventory.json` (the install folder or its `game/`). It reads source only, never runs game code, and emits candidate metadata, not dialogue:
  - native `Replay("label")` and `renpy.call_replay("label")` uses;
  - `--hook NAME` (repeatable): a game's own registration function, matched only at line start as `call NAME(`, `$ NAME(` or `NAME(` with a quoted scene name first (assignments and `Function(NAME, ...)` are missed);
  - `--suffix _scene`: **every** label ending in the suffix becomes a candidate (registered or not), mapped to the scene name without it;
  - `script_version` (use it for the version check above), `duplicate_labels` (mod overrides), `compiled_only_files` and `archives_not_inspected` (code it could not read). `tl/`, `saves/`, `cache/`, `_private` and dotted labels are skipped.

  Its matches are evidence to inspect, not a complete or validated catalog.
- Prefer native replay registrations and user-facing labels. If filtering to a specific scene category, use an explicit reviewed catalog or reliable game metadata. Keyword-only matching also finds conversations, setup, text responses, and internal description loops.

## Build the replay flow

- Resolve each catalog entry to an installed label and its actual parameters. Do not assume every scene uses the same suffix, accepts a replay keyword, or returns normally. Avoid launching local continuations and initialization helpers.
- Use Ren'Py's replay context (`renpy.call_replay`, `Replay`, `EndReplay`) where suitable. Defaults may initialize a whole world, or the game may create essential objects only under `start`; determine which before launching scenes from the main menu.
- Populate only the replay's required state: characters, locations, schedules, history, inventory, and progression as appropriate. Carry customized names as plain data instead of sharing mutable characters with the active game.
- Trace the real requirement variables and units. Label controls using the game's terms, identify requirements across supported branches, and make the range cover them. Do not invent a universal cap: a 0–5 control failed a real scene requiring 6, with later choices requiring 8.
- A native replay mode may still grant progress or advance time. End gallery replays before those side effects. Keep any callback or completion interception conditional on this extension's active replay flag; chain existing callbacks and preserve normal gameplay.
  For example, with `default gallery_replay = False` set to True only by the gallery's own launch:

  ```python
  init python:
      _prior_end = some_game_end_callback          # the game's hook, if any
      def gallery_end_scene(*args, **kwargs):
          if gallery_replay and _in_replay:
              renpy.end_replay()                    # skip rewards/time advance
          return _prior_end(*args, **kwargs)
  ```
- Store restoration does not necessarily restore class caches or shared displayables. Identify affected mutable state and restore it in `finally`, preserving object identity where needed.
- Keep an exit action available through scene transitions. Some games clear the entire screens layer. A dedicated context-cleared layer can keep the exit button available and disappear correctly when replay ends.
- Add the requested menu entry and return flow. Make search, filters, pagination, empty results, and keyboard exit usable at the game's actual virtual resolution. An empty search result must not offer an invalid scene.

Read [references/compatibility-and-testing.md](references/compatibility-and-testing.md) when adapting to the runtime, choosing state isolation, or validating the implementation.

## Verify and install

Use a working copy when the installation is protected or staging materially reduces risk. Copy writable script/compiled-script files; symlink only immutable assets. Include a writable copy of the matching engine if compilation would write into its protected common scripts.

Compile with the matching runtime, render the actual gallery, and test the real menu button. Check catalog coverage, filtering, nonzero control values, early exit, normal completion, and unchanged active-game progression. Use a neutral fixture for completion/isolation tests and representative real scenes for launch checks. State exactly whether validation covered launch or full completion.

Install only the reviewed changed files: the `.rpy` sources you changed or added (Ren'Py compiles them to `.rpyc` on the next start; ship a matching `.rpyc` only if the game has no `.rpy` for that file). Ask the user before writing into the installed game. Back up each original outside `game/` (Ren'Py loads every `.rpy`/`.rpyc` under `game/`, so a backup left there runs too), check the sources have not changed since staging, and verify the installed copies, for example:

```text
mkdir -p ../gallery-backup && cp -p game/screens.rpy ../gallery-backup/
sha256sum staged/game/screens.rpy staged/game/gallery.rpy   # compare with the installed files after copying
```

Do not modify unrelated supporter unlocks, artwork, dialogue, engine settings, or user saves.

Report where to open the gallery, verified coverage, meaningful remaining limitations, and backup location. Request a restart when required for the game to load changed scripts.

## Tests

`python3 tests/test_inspect.py` runs the inspector against a tiny fixture game and exits 0 on success.
