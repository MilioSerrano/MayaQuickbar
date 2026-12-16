"""On-disk storage for the shortcut bar.

One JSON file holds the buttons, another the few panel preferences. Both are
written atomically, because Maya exiting mid-write is the one failure that would
cost an artist a bar they had spent time arranging.

A bar is personal, so it is saved under the artist's own Maya preferences rather
than next to this file. Once the package is deployed from source control, the
package directory belongs to everybody and is the wrong place to write.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

#: The package directory, and the folder that has to be on ``sys.path`` for
#: ``import MayaQuickbar`` to work -- the one holding the package, not the
#: package itself.
#:
#: Worth having because the package may be launched from a network share by a
#: menu that only puts that share on ``sys.path`` when a tool is run from it.
#: A shelf button pressed first thing, or a panel Maya restores at startup,
#: would otherwise fail to import before the menu was ever used.
PACKAGE_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = PACKAGE_DIR.parent


#: Button and panel preferences, separate from the package in Maya's ``scripts`` folder.
DATA_FOLDER = "MayaQuickbar_prefs"
_LEGACY_DATA_FOLDER = "MayaShortcuts_prefs"


def _user_app_dir() -> Path:
    """The artist's Maya folder, e.g. ``Documents/maya``.

    ``internalVar(userAppDir=True)`` is the unversioned root, not the
    ``maya/2027`` folder, so a bar saved under it is shared by every Maya
    version the artist runs. It already honours MAYA_APP_DIR, which this file's
    own location cannot tell us anything about.
    """
    root = ""
    try:
        import maya.cmds as cmds

        root = cmds.internalVar(userAppDir=True) or ""
    except Exception:
        root = ""
    if not root:
        # Batch-mode imports and bare-interpreter unit runs land here.
        root = os.environ.get("MAYA_APP_DIR") or "~/maya"
    return Path(root).expanduser()


def _user_data_dir() -> Path:
    """``<userAppDir>/MayaQuickbar_prefs``: one bar per artist, for all versions.

    Never inside the package folder: that is replaced whenever the tool is
    updated or reinstalled, and would take every artist's bar with it.
    If an earlier ``MayaShortcuts_prefs`` folder exists and the new folder does
    not yet exist, its saved files are copied over automatically.
    """
    app_dir = _user_app_dir()
    target = app_dir / DATA_FOLDER
    legacy = app_dir / _LEGACY_DATA_FOLDER
    if not target.exists() and legacy.is_dir():
        try:
            import shutil

            shutil.copytree(legacy, target)
        except Exception:
            pass
    return target


DATA_DIR = _user_data_dir()
SHORTCUTS_FILE = DATA_DIR / "shortcuts.json"
CONFIG_FILE = DATA_DIR / "config.json"

# Shortcut kinds.
KIND_MEL = "mel"
KIND_PYTHON = "python"

KINDS = (KIND_MEL, KIND_PYTHON)

#: Where a hand-written shortcut goes when nobody says otherwise, and the
#: heading anything ungrouped is shown under. Without it, a button with no
#: heading draws no heading of its own and so appears to belong to whichever
#: group happens to sit above it.
CUSTOM_GROUP = "Custom"

DEFAULTS = {
    "columns": 2,
    "show_groups": True,
    "raise_if_open": True,
    #: The bar in its own borderless window over Maya instead of a dockable
    #: panel, so its background can be see-through.
    "overlay": False,
    #: Percent of the background painted in the overlay. 0 is clear, and also
    #: lets clicks between buttons through to Maya.
    "overlay_background": 0,
    #: Subtle drop shadow under buttons when shown in overlay mode.
    "button_shadow": True,
    #: ``[x, y, width, height]`` of the buttons on screen, or empty for a first
    #: opening. Shared by the overlay and the floating panel, so switching
    #: between them leaves the bar where it was.
    "window_geometry": [],
    #: Open the bar centred on the mouse. Only its size is saved meanwhile, so
    #: turning this off goes back to the last place it was put.
    "open_at_cursor": False,
    #: The overlay disappears while the mouse is elsewhere, and on Windows then
    #: lets every click through to Maya.
    "hide_when_away": False,
    #: Names of the categories shown folded, buttons hidden under the heading.
    "collapsed": [],
}

def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def read_json(path: str | Path, fallback: Any = None) -> Any:
    path = Path(path)
    if not path.is_file():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def write_json(path: str | Path, payload: Any) -> None:
    """Write via a temporary file, so an interrupted write cannot truncate.

    ``replace`` is atomic where the filesystem allows it and, unlike ``rename``,
    does not need the destination removing first -- which was the window where
    a crash used to leave no file at all.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------

def load() -> dict[str, Any]:
    data = dict(DEFAULTS)
    stored = read_json(CONFIG_FILE, {}) or {}
    if isinstance(stored, dict):
        data.update(stored)
        # Saved before the floating panel shared the overlay's position.
        if "window_geometry" not in stored and stored.get("overlay_geometry"):
            data["window_geometry"] = stored["overlay_geometry"]
    return data


def save(data: dict[str, Any]) -> None:
    write_json(CONFIG_FILE, data)


def get(key: str) -> Any:
    return load().get(key, DEFAULTS.get(key))


def set_value(key: str, value: Any) -> None:
    data = load()
    data[key] = value
    save(data)


# ---------------------------------------------------------------------------
# Shortcuts
# ---------------------------------------------------------------------------

def blank(label: str = "", command: str = "", kind: str = KIND_PYTHON,
          group: str = "") -> dict[str, Any]:
    """A fully populated shortcut record.

    Every field is always present, so the UI and the runner never have to guess
    whether a key is missing or deliberately empty.
    """
    return {
        "label": label,
        "kind": kind,
        "command": command,
        "group": group,
        "tooltip": "",
        # Learned on first use when a command opens one Maya panel.
        "workspace_control": "",
        #: ``#rrggbb``, or empty for the toolset's ordinary button grey.
        "color": "",
    }


def normalise(record: Any) -> dict[str, Any]:
    """Fill in anything a hand-edited or older record is missing."""
    filled = blank()
    if isinstance(record, dict):
        for key, value in record.items():
            if key in filled:
                filled[key] = value
    if filled["kind"] not in KINDS:
        filled["kind"] = KIND_PYTHON
        filled["command"] = ""
    filled["label"] = str(filled["label"] or "")
    filled["command"] = str(filled["command"] or "")
    filled["group"] = str(filled["group"] or "")
    filled["color"] = clean_color(filled["color"])
    return filled


def clean_color(value: Any) -> str:
    """``#rrggbb`` in lower case, or empty for anything else.

    A hand-edited or imported file can hold any string here, and a malformed
    colour pasted into a stylesheet silently drops every rule after it.
    """
    text = str(value or "").strip().lower()
    if len(text) == 7 and text[0] == "#" and all(c in "0123456789abcdef" for c in text[1:]):
        return text
    return ""


def default_shortcuts() -> list[dict[str, Any]]:
    return []


def load_shortcuts() -> list[dict[str, Any]]:
    """The saved bar, or an empty bar on first run.

    An empty list means the artist has no buttons, which is a choice worth respecting.
    """
    stored = read_json(SHORTCUTS_FILE, None)
    if stored is None:
        return default_shortcuts()
    if isinstance(stored, dict):
        stored = stored.get("shortcuts") or []
    if not isinstance(stored, list):
        return default_shortcuts()
    return [normalise(record) for record in stored
            if isinstance(record, dict) and record.get("kind") in KINDS]


def save_shortcuts(records: list[dict[str, Any]]) -> None:
    write_json(SHORTCUTS_FILE, [normalise(record) for record in records
                                if isinstance(record, dict) and record.get("kind") in KINDS])


def reset_shortcuts() -> list[dict[str, Any]]:
    """Clear every saved shortcut."""
    save_shortcuts([])
    return load_shortcuts()


# ---------------------------------------------------------------------------
# Backup and transfer
# ---------------------------------------------------------------------------

#: Bumped only if the shape below changes in a way an older reader would get
#: wrong. Readers accept anything at or below their own number.
BUNDLE_VERSION = 1

BUNDLE_FORMAT = "MayaQuickbar"


def export_bundle() -> dict[str, Any]:
    """Everything personal about this bar, as one JSON-able payload.

    The buttons and the panel preferences travel together: restoring the
    buttons but not the column count still leaves the artist rearranging
    things, which is the situation this is meant to avoid.
    """
    try:
        import maya.cmds as cmds

        maya_version = str(cmds.about(version=True) or "")
    except Exception:
        maya_version = ""

    return {
        "format": BUNDLE_FORMAT,
        "version": BUNDLE_VERSION,
        "exported": datetime.now().astimezone().isoformat(timespec="seconds"),
        "maya": maya_version,
        "user": os.environ.get("USERNAME") or os.environ.get("USER") or "",
        "config": load(),
        "shortcuts": load_shortcuts(),
    }


def write_bundle(path: str | Path) -> Path:
    """Write the bundle, adding a .json suffix if the name has none."""
    path = Path(path)
    if not path.suffix:
        path = path.with_suffix(".json")
    write_json(path, export_bundle())
    return path


def read_bundle(path: str | Path) -> dict[str, Any]:
    """Parse an exported bundle, or raise ``ValueError`` saying why not.

    A bare list is accepted as well as a bundle, because that is what
    ``shortcuts.json`` itself looks like: someone restoring from a backup of
    their Maya preferences has that file and not an export.
    """
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"There is no file at {path}.")
    except (OSError, ValueError):
        raise ValueError(f"{path.name} is not readable as JSON.")

    if isinstance(data, list):
        return {"config": {}, "shortcuts": [normalise(r) for r in data
                                        if isinstance(r, dict) and r.get("kind") in KINDS]}

    if not isinstance(data, dict):
        raise ValueError(f"{path.name} does not hold a shortcut bar.")

    records = data.get("shortcuts")
    if not isinstance(records, list):
        raise ValueError(f"{path.name} has no shortcuts in it.")

    if data.get("version", 0) > BUNDLE_VERSION:
        raise ValueError(
            f"{path.name} was written by a newer version of the tool "
            f"(format {data.get('version')}, this reads {BUNDLE_VERSION}).")

    stored = data.get("config")
    return {
        "config": stored if isinstance(stored, dict) else {},
        "shortcuts": [normalise(r) for r in records
                      if isinstance(r, dict) and r.get("kind") in KINDS],
    }


def backup_bundle() -> Path:
    """Snapshot the current bar, so an unwanted import can be undone."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = DATA_DIR / "backups" / f"MayaQuickbar-{stamp}.json"
    count = 1
    while path.exists():
        count += 1
        path = DATA_DIR / "backups" / f"MayaQuickbar-{stamp}-{count}.json"
    write_json(path, export_bundle())
    return path


def _signature(record: dict[str, Any]) -> tuple[str, str, str]:
    return (record.get("kind", ""), record.get("command", ""),
            record.get("label", ""))


def import_bundle(bundle: dict[str, Any], replace: bool = True) -> tuple[int, Path]:
    """Apply a bundle, returning ``(buttons added, backup written)``.

    The current bar is always snapshotted first. Importing the wrong file is
    an easy mistake and, without this, an unrecoverable one.
    """
    backup = backup_bundle()
    incoming = [normalise(r) for r in bundle.get("shortcuts", [])
                if isinstance(r, dict) and r.get("kind") in KINDS]

    if replace:
        records = incoming
        added = len(incoming)
    else:
        records = load_shortcuts()
        seen = {_signature(r) for r in records}
        new = [r for r in incoming if _signature(r) not in seen]
        records = records + new
        added = len(new)

    save_shortcuts(records)

    stored = bundle.get("config") or {}
    if stored:
        data = load()
        data.update({k: v for k, v in stored.items() if k in DEFAULTS})
        save(data)

    return added, backup


def groups(records: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    """``[(group, [record, ...]), ...]`` in first-seen order."""
    order = []
    buckets = {}
    for record in records:
        name = record.get("group") or ""
        if name not in buckets:
            buckets[name] = []
            order.append(name)
        buckets[name].append(record)
    return [(name, buckets[name]) for name in order]


# ---------------------------------------------------------------------------
# Rearranging
#
# All of these take the list and hand back a new one in display order: every
# group contiguous, groups in the order they first appear. Records are matched
# by identity rather than by value, since two buttons can be exact copies, and
# a moved record is updated in place so the caller's references stay valid.
# ---------------------------------------------------------------------------

Records = list[dict[str, Any]]


def ordered(records: Records) -> Records:
    """The records exactly as the panel shows them."""
    return [record for _, members in groups(records) for record in members]


def _position(records: Records, record: dict[str, Any]) -> int | None:
    for index, candidate in enumerate(records):
        if candidate is record:
            return index
    return None


def _group_of(record: dict[str, Any]) -> str:
    return record.get("group") or ""


def group_names(records: Records) -> list[str]:
    return [name for name, _ in groups(records)]


def place_record(records: Records, record: dict[str, Any],
                 target: dict[str, Any], after: bool = False) -> Records:
    """Move ``record`` next to ``target``, joining ``target``'s group."""
    if record is target:
        return ordered(records)
    flat = ordered(records)
    source = _position(flat, record)
    if source is None or _position(flat, target) is None:
        return flat
    del flat[source]
    record["group"] = _group_of(target)
    flat.insert(_position(flat, target) + (1 if after else 0), record)
    return ordered(flat)


def move_to_group(records: Records, record: dict[str, Any], group: str) -> Records:
    """Move ``record`` to the top of ``group``, creating it at the end if new."""
    flat = ordered(records)
    source = _position(flat, record)
    if source is None:
        return flat
    del flat[source]
    record["group"] = group
    first = next((i for i, r in enumerate(flat) if _group_of(r) == group), None)
    if first is None:
        flat.append(record)
    else:
        flat.insert(first, record)
    return ordered(flat)


def move_to_end(records: Records, record: dict[str, Any]) -> Records:
    """Move ``record`` to the very end, into whichever group is last."""
    flat = ordered(records)
    source = _position(flat, record)
    if source is None:
        return flat
    del flat[source]
    if flat:
        record["group"] = _group_of(flat[-1])
    flat.append(record)
    return ordered(flat)


def step_record(records: Records, record: dict[str, Any], step: int) -> Records:
    """One place earlier or later, crossing into the next heading at an edge.

    Moving past the last button of a group puts it at the top of the next one
    rather than swapping it with a stranger, which is how a button changes
    group without anybody retyping a heading name.
    """
    flat = ordered(records)
    index = _position(flat, record)
    if index is None:
        return flat
    neighbour_index = index + step
    if not 0 <= neighbour_index < len(flat):
        return flat
    neighbour = flat[neighbour_index]
    if _group_of(neighbour) == _group_of(record):
        flat[index], flat[neighbour_index] = neighbour, record
    else:
        record["group"] = _group_of(neighbour)
    return ordered(flat)


def move_group(records: Records, group: str, before: str | None) -> Records:
    """Move a whole group in front of ``before``, or to the end for ``None``."""
    buckets = groups(records)
    names = [name for name, _ in buckets]
    if group not in names or group == before:
        return ordered(records)
    members = dict(buckets)
    names.remove(group)
    if before is None or before not in names:
        names.append(group)
    else:
        names.insert(names.index(before), group)
    return [record for name in names for record in members[name]]


def step_group(records: Records, group: str, step: int) -> Records:
    names = group_names(records)
    if group not in names:
        return ordered(records)
    index = names.index(group) + step
    if not 0 <= index < len(names):
        return ordered(records)
    if step < 0:
        return move_group(records, group, names[index])
    after = names[index + 1] if index + 1 < len(names) else None
    return move_group(records, group, after)


def rename_group(records: Records, old: str, new: str) -> Records:
    """Rename a group. Naming it after one that exists merges the two."""
    for record in records:
        if _group_of(record) == old:
            record["group"] = new
    return ordered(records)


def color_group(records: Records, group: str, color: str) -> Records:
    color = clean_color(color)
    for record in records:
        if _group_of(record) == group:
            record["color"] = color
    return ordered(records)
