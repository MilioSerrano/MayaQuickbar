"""Commands an artist can put on a hotkey.

Registered as Maya runtime commands, which is what the Hotkey Editor lists and
binds keys to. They are saved with the artist's own Maya preferences, so once
created they work in every later session, before the bar has been opened.

No key is bound here. Maya's default hotkey set is locked, so binding one would
mean creating and switching the artist's hotkey set for them; they choose the
key in the Hotkey Editor instead.
"""

from __future__ import annotations

import maya.cmds as cmds
import maya.mel as mel

from . import config

#: Where the commands are filed in the Hotkey Editor's Custom Scripts list.
CATEGORY = "Custom Scripts.Maya Quickbar"

#: ``(name, annotation, call)``: ``call`` is run on ``MayaQuickbar.ui``.
COMMANDS = (
    ("MayaQuickbarShowHide",
     "Show or hide Maya Quickbar", "toggle()"),
    ("MayaQuickbarOverlay",
     "Switch Maya Quickbar between the see-through overlay and "
     "a dockable panel", "toggle_overlay()"),
)


def _code(call: str) -> str:
    # The tools folder is put on sys.path here too: a hotkey pressed first
    # thing in a session may come before whatever launches the tool has run.
    return ("import sys\n"
            f"root = r'{config.PACKAGE_ROOT}'\n"
            "if root not in sys.path:\n"
            "    sys.path.append(root)\n"
            "import MayaQuickbar.ui as maya_ui\n"
            f"maya_ui.{call}")


def register() -> list[str]:
    """Create the commands, or bring existing ones up to date. Returns their names."""
    for name, annotation, call in COMMANDS:
        settings = {
            "annotation": annotation,
            "category": CATEGORY,
            "commandLanguage": "python",
            "command": _code(call),
        }
        if cmds.runTimeCommand(name, exists=True):
            cmds.runTimeCommand(name, edit=True, **settings)
        else:
            cmds.runTimeCommand(name, **settings)
    return [name for name, _, _ in COMMANDS]


def open_editor() -> tuple[bool, str]:
    """Register the commands and open the Hotkey Editor. Returns ``(ok, message)``."""
    try:
        register()
    except Exception as error:
        return False, f"Could not create the hotkey commands: {error}"
    try:
        mel.eval("HotkeyPreferencesWindow")
    except Exception:
        return True, ("Hotkey commands created. Open Windows > Settings/Preferences > "
                      "Hotkey Editor to give them a key.")
    return True, ("In the Hotkey Editor, set Edit Hotkeys For to Custom Scripts, "
                  "open Maya Quickbar, and give MayaQuickbarShowHide or "
                  "MayaQuickbarOverlay a key.")
