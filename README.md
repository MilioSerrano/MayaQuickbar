# Maya Quickbar

A customizable, dockable or see-through overlay command bar for your Maya MEL, Python, and plugin tools.

Add commands you use often (or pick them straight from Maya menus, shelves, and plugins like Zoo Tools & mGear), organize them into collapsible headings, and share layouts as presets.

## Install & Open
Drag `install_MayaQuickbar.py` into Maya's viewport to install, reinstall, or uninstall **Maya Quickbar** (requires Maya 2025+ / PySide6; does not modify `userSetup.py`).

You can also open the bar anytime from Maya's Script Editor:

```python
import MayaQuickbar
MayaQuickbar.show()
```

To open Maya Quickbar automatically at startup, add this to your `userSetup.py`:

```python
import maya.cmds as cmds
cmds.evalDeferred("import MayaQuickbar; MayaQuickbar.show()", lowestPriority=True)
```

## Add a Button
- Press **New** (or choose **… > Pick tool from Maya...**).
- Click **Pick from Maya** and click any Maya menu item, submenu, shelf button, toolbar icon, or pure-Qt plugin menu (such as Zoo Tools or mGear), or choose **Python** / **MEL** and enter a command yourself.
- Set its label, heading, colour, and optional tooltip, then click **Test** before saving.

## Arrange & Edit
- Left-click a button to run it.
- Drag buttons to rearrange them; click headings to collapse/expand and drag headings to reorder.
- Right-click a button to edit, duplicate, recolour, move to a category, or remove it.
- Use the **…** menu to choose 1–4 **Columns**, toggle **Show headings**, **Export preset...**, **Import preset...**, **Open my settings folder**, **Reload from disk**, or **Clear all buttons**.

## Panel Options
- **Overlay (see-through background):** Borderless floating window over Maya with clear passthrough (0%) or tinted background (25%–100%) and optional **Button drop shadows** (on by default).
- **Fade mode:** Fade a floating or overlay bar out when the cursor leaves it, and bring it back on hover.
- **Open at cursor:** Center a floating or overlay bar on the mouse when opened.
- **Raise a panel that is already open:** Buttons that open a Maya `workspaceControl` remember and raise that panel on later clicks.

## Hotkeys
Choose **… > Hotkeys...**, then in Maya's Hotkey Editor select **Custom Scripts > Maya Quickbar**:
- `MayaQuickbarShowHide` — show or hide Maya Quickbar
- `MayaQuickbarOverlay` — switch between overlay and dockable panel

## Presets & Settings
Your buttons and preferences live in your Maya preferences under `MayaQuickbar_prefs` (any existing `MayaShortcuts_prefs` are migrated automatically). Use **Export preset...** and **Import preset...** to back up or transfer presets.

For a quick state report:

```python
import MayaQuickbar
MayaQuickbar.diagnose()
```

© 2026 Maya Quickbar
