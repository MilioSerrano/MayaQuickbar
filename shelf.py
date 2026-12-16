"""Putting a launcher for the bar on the artist's shelf.

This writes to the artist's own Maya shelf preferences and to nothing else. It
never edits a studio shelf file, and it never adds a second copy of a button
that is already there -- pressing the button twice updates the existing
launcher rather than littering the shelf.
"""

from __future__ import annotations

import maya.cmds as cmds
import maya.mel as mel

from . import config

LABEL = "Maya Quickbar"
ANNOTATION = "Open Maya Quickbar"

#: How an existing launcher is recognised on a shelf, whoever put it there.
SIGNATURE = "MayaQuickbar"

ICON_NAMES = (
    "MayaQuickbar_Icon.png",
    "MayaQuikbar_Icon.png",
    "MayaQuickbar.png",
)

#: Maya's own fallback, for the case where the icon did not sync.
FALLBACK_ICON = "commandButton.png"


def command() -> str:
    """What the shelf button runs.

    It puts the tools folder on ``sys.path`` itself rather than assuming it is
    there. A launcher menu may only add that folder when a tool is launched
    from it, so a shelf button pressed first thing in a fresh Maya would otherwise
    fail to import -- which is exactly when someone would press it.
    """
    return ("import sys\n"
            f"root = r'{config.PACKAGE_ROOT}'\n"
            "if root not in sys.path:\n"
            "    sys.path.append(root)\n"
            "import MayaQuickbar\n"
            "MayaQuickbar.show()")


def icon_path() -> str:
    """The shipped icon, or Maya's generic one if it did not sync."""
    icons_dir = config.PACKAGE_DIR / "icons"
    for name in ICON_NAMES:
        candidate = icons_dir / name
        if candidate.is_file():
            return str(candidate)
    return FALLBACK_ICON


def shelf_parent() -> str:
    """Maya's shelf tab layout, or "" when the shelves are not up."""
    try:
        top = mel.eval("$_MayaQuickbarTop = $gShelfTopLevel")
    except Exception:
        return ""
    if not top:
        return ""
    try:
        return top if cmds.tabLayout(top, query=True, exists=True) else ""
    except Exception:
        return ""


def active_shelf() -> str:
    """The shelf tab on top right now, or "".

    In batch mode, and in a GUI session before the shelves have been built,
    there is no answer -- which is a normal state, not an error.
    """
    top = shelf_parent()
    if not top:
        return ""
    try:
        return cmds.tabLayout(top, query=True, selectTab=True) or ""
    except Exception:
        return ""


def existing_button(shelf: str) -> str:
    """A launcher already on that shelf, by name, or "".

    Matched on the command rather than the label, so a button an artist has
    renamed is still recognised and updated instead of duplicated.
    """
    try:
        children = cmds.shelfLayout(shelf, query=True, childArray=True) or []
    except Exception:
        return ""
    for child in children:
        try:
            command = cmds.shelfButton(child, query=True, command=True) or ""
        except Exception:
            # Separators and anything else that is not a shelf button.
            continue
        if SIGNATURE in command:
            return child
    return ""


def save_shelves() -> bool:
    """Write the shelves to disk now, rather than at a clean exit.

    Maya only saves shelves when it closes properly, so without this a crash
    loses the button and the artist has to add it again.
    """
    top = shelf_parent()
    if not top:
        return False
    try:
        mel.eval(f'saveAllShelves "{top}"')
        return True
    except Exception:
        return False


def add_to_shelf() -> tuple[bool, str]:
    """Put the launcher on the active shelf. Returns ``(ok, message)``."""
    shelf = active_shelf()
    if not shelf:
        return False, "No shelf is active. Open Maya's shelves and try again."

    icon = icon_path()
    settings = {
        "label": LABEL,
        "annotation": ANNOTATION,
        "image": icon,
        "image1": icon,
        "imageOverlayLabel": "",
        "command": command(),
        "sourceType": "python",
    }

    found = existing_button(shelf)
    try:
        if found:
            cmds.shelfButton(found, edit=True, **settings)
        else:
            cmds.shelfButton(parent=shelf, **settings)
    except Exception as error:
        return False, str(error) or "Maya would not add the shelf button."

    save_shelves()
    if found:
        return True, f"Updated the existing button on the {shelf} shelf."
    if icon == FALLBACK_ICON:
        return True, (f"Added to the {shelf} shelf, with Maya's default icon "
                      "-- MayaQuickbar/icons did not sync.")
    return True, f"Added to the {shelf} shelf."
