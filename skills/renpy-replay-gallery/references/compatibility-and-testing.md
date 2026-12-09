# Runtime compatibility and replay verification

## Read the bundled implementation

Use local engine code to confirm APIs and syntax before reaching for external documentation. Relevant files include `renpy/game.py` (`call_replay`), `renpy/common/00action_other.rpy` (`Replay`, `EndReplay`, `Function`), `renpy/ast.py` (`Label` and callbacks), and the parameter and test modules. File locations differ by version.

Ren'Py 7 typically uses Python 2; Ren'Py 8 uses Python 3. Keep shipped scripts compatible with the target interpreter. Development helpers can use a separate Python 3 interpreter.

Observed differences worth checking:

- A Ren'Py 7.5 game (exact cause not isolated; possibly its `config.script_version` compatibility settings) rejected `[len(matches)]` and `[page + 1]` text substitutions. Compute a variable or format the text with a Python expression first.
- That runtime lacked `renpy.set_screen_variable`. In test tooling, `renpy.get_screen(name).scope[...]` worked, followed by `renpy.restart_interaction()`. Production screen actions should use the runtime's supported screen-variable APIs.
- `show screen ... onlayer ...` was rejected by the older parser. `renpy.show_screen(name, _layer=...)` worked. Confirm availability in the actual engine.
- Ren'Py can replace `dict` and `list` in the store with rollback-aware types. `ast.literal_eval` produces built-in containers; check those using `builtins.dict`/`builtins.list` on Python 3, `__builtin__` on Python 2, or suitable abstract interfaces. Never use arbitrary `eval` for gallery input.
- A release build's parameter binder can ignore mistakes. Validate required and unexpected arguments explicitly or use a compatible strict binder without evaluating defaults.
- Inspect existing wrappers as well as scene signatures. In one installed mod, wrappers passed a replay keyword to scene bodies that accepted no parameters. Calling those existing bodies directly with the replay flag already in scope fixed gallery playback without changing narrative content.

## State and completion

`call_replay` backs up and cleans stores, runs default statements, applies supplied scope, and restores stores afterward in the inspected engines. Verify the implementation in the target version. A shared object reachable from an init-time registry can still be mutated even when the variable referencing it is restored.

Check especially:

- Class-level schedule caches holding character references.
- Shared Live2D textures and outfit displayables.
- Persistent writes, automatic saving, and the save menu during replay.
- Scene completion labels that grant progress before returning or call navigation indefinitely.
- Return-stack resets, recursive menu calls, and scenes that fall through into another label.

For a game-specific completion callback, preserve the prior callback and use an extension-owned replay flag together with `_in_replay`. Intercept only known completion/navigation endpoints while that flag is active. Avoid intercepting setup labels needed to start the scene. Test that ordinary gameplay still uses the original path.

Use defaults or a known initialization routine instead of constructing a partial set of plausible variables. For each exposed progression value, verify its actual value inside a running replay, including a value above the previous failing threshold. Scene-specific histories may still need presets; don't claim high stats recreate every possible quest path.

## Staging and display

A staged source tree must not contain writable `.rpyc`, `.rpymc`, or Python bytecode symlinks pointing back to protected originals. Compilation can update those files. Keep asset links separate from writable engine/source files and do not deploy validation hooks or modified test preferences.

Run commands with an isolated save directory. Adapt the actual bundled launcher, for example:

```text
<bundled-python> <launcher.py> --savedir <temporary-save-directory> <staged-project> compile
<bundled-python> <launcher.py> --savedir <temporary-save-directory> <staged-project> test <test-name>
```

Use the test parser shipped with that runtime. Ren'Py 7.5 accepted `testcase`, ordinary expression assertions, `run`, and quoted button targets; the newer runtime also supported suites and newer assertion syntax. Do not copy a newer test suite into an older game unchanged.

An older Linux runtime in WSL selected SDL's dummy driver and could not render. Where an X11 display was available, `SDL_VIDEODRIVER=x11 RENPY_RENDERER=gl2` worked. Software rendering produced misleading visual and click-coordinate artifacts in that environment. This is a conditional test workaround, not a setting to impose on a user's game. Honor environment permissions for GUI execution.

Use actual `config.screen_width` and `config.screen_height`; inspect a rendered screenshot for clipped pagination, long scene titles, filters, and detail panels. Keep any scaled design canvas proportional and verify hit targets after scaling.

## Evidence of success

A useful verification run checks:

1. The real front-menu entry opens the browser; the existing in-game replay route reaches the same catalog.
2. Catalog labels exist, mod counts match reviewed registrations, and representative excluded entries stay excluded.
3. Search, category changes, pagination, selection, and settings work in the rendered screen.
4. A neutral fixture asserts replay state, can be exited early, and a separate fixture reaches the native completion path automatically.
5. Original character values, completed-scene sets, time, and affected caches match their pre-replay state.
6. Representative native and mod scenes launch, including direct-call compatibility cases.

Use a fixture that waits for input for the early-exit test. A short timed pause may finish before the test runner clicks End Replay. Use a distinct completion fixture to test automatic return without racing dialogue typewriter effects.

Check a final success marker or completed assertions, not just process exit code. Closing the test window early produced a successful exit code with tests still pending. A stopped run is incomplete evidence; rerun only the interrupted checks.
