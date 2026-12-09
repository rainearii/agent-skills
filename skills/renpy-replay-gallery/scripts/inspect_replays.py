#!/usr/bin/env python3
"""Read-only, source-level Ren'Py replay discovery; never executes game code."""
import argparse
import json
from pathlib import Path
import re

LABEL = re.compile(
    r"^label\s+([A-Za-z_]\w*(?:\.\w+)*)\s*(?:\(([^\n]*)\))?\s*:", re.M
)
NATIVE = re.compile(
    r"\b(Replay|renpy\.call_replay)\s*\(\s*(['\"])([A-Za-z_]\w*)\2([^\n]*)"
)


def hook_pattern(hooks):
    """Game-specific registration calls, e.g. `call add_scene("x", ...)`."""
    if not hooks:
        return None
    names = "|".join(re.escape(h) for h in hooks)
    return re.compile(
        r"^\s*(?:call\s+|\$\s*)?(" + names + r")\s*\(\s*"
        r"(['\"])([A-Za-z_]\w*)\2([^\n]*)", re.M
    )
SKIP = {"tl", "saves", "cache", "__pycache__"}


def inspect(game, hooks=(), suffix=""):
    registration = hook_pattern(hooks)
    labels = {}
    registrations = {}
    source_count = 0
    for path in sorted(game.rglob("*.rpy")):
        relative = path.relative_to(game)
        if SKIP.intersection(relative.parts):
            continue
        source_count += 1
        source = path.read_text(encoding="utf-8-sig", errors="replace")
        # Exclude commented examples; retain line numbers for source review.
        source = "\n".join(
            "" if line.lstrip().startswith("#") else line
            for line in source.splitlines()
        )
        for match in LABEL.finditer(source):
            name, parameters = match.groups()
            if "." in name or name.startswith("_"):
                continue
            labels.setdefault(name, []).append({
                "file": relative.as_posix(),
                "line": source.count("\n", 0, match.start()) + 1,
                "parameters": parameters or "",
            })
        matches = list(NATIVE.finditer(source))
        if registration:
            matches += registration.finditer(source)
        for match in matches:
            kind, _, scene, tail = match.groups()
            registrations.setdefault(scene, []).append({
                "hook": kind,
                "file": relative.as_posix(),
                "line": source.count("\n", 0, match.start()) + 1,
                "arguments": tail.strip().lstrip(",").strip().rstrip(")").strip()[:200],
            })

    scenes = set(registrations)
    if suffix:
        scenes.update(name[:-len(suffix)] for name in labels if name.endswith(suffix))
    candidates = []
    for scene in sorted(scenes):
        target = scene + suffix if suffix and scene + suffix in labels else scene
        candidates.append({
            "scene": scene,
            "suggested_target": target if target in labels else None,
            "target_declarations": labels.get(target, []),
            "registrations": registrations.get(scene, []),
        })
    compiled_only = [
        path.relative_to(game).as_posix() for path in sorted(game.rglob("*.rpyc"))
        if not SKIP.intersection(path.relative_to(game).parts)
        and not path.with_suffix(".rpy").exists()
    ]
    version = game / "script_version.txt"
    return {
        "game": str(game),
        "script_version": version.read_text(errors="replace").strip() if version.exists() else None,
        "source_files": source_count,
        "top_level_labels": len(labels),
        "duplicate_labels": {name: definitions for name, definitions in labels.items() if len(definitions) > 1},
        "compiled_only_files": compiled_only,
        "archives_not_inspected": [path.relative_to(game).as_posix() for path in sorted(game.rglob("*.rpa"))],
        "replay_candidates": candidates,
        "limitations": [
            "Line-oriented source discovery; dynamic and multiline registrations may be missed.",
            "Suffixes and completion hooks are candidates, not scene classification or runtime validation.",
            "Label overrides, init order, wrapper calls, and required state need separate inspection.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Game directory or installation containing game/")
    parser.add_argument("--hook", action="append", default=[],
                        help="Game-specific registration function (repeatable), e.g. add_replayable_scene")
    parser.add_argument("--suffix", default="",
                        help="Label suffix marking a scene body, e.g. _scene: label x_scene -> scene x")
    parser.add_argument("--output", type=Path, help="Write JSON here instead of stdout")
    args = parser.parse_args()
    game = args.directory.expanduser().resolve()
    if (game / "game").is_dir():
        game /= "game"
    if not game.is_dir():
        parser.error("Game directory does not exist")
    payload = json.dumps(inspect(game, args.hook, args.suffix), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
