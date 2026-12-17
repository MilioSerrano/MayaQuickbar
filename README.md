<p align="center">
  <img src="icons/MayaQuickbar_splash.png" alt="Maya Quickbar" width="440">
</p>

<p align="center">
  A customizable, dockable or see-through overlay command bar for your Maya MEL, Python, and plugin tools.
</p>

---

## Install & Launch

1. Drag `install_MayaQuickbar.py` into Maya's viewport from any folder.
2. Choose **Install** (or **Reinstall** / **Uninstall** if already installed). The installer copies the package into your Maya `scripts/MayaQuickbar` folder, adds a shelf launcher, and opens the bar without modifying `userSetup.py`.

Open Maya Quickbar anytime from the Script Editor or your shelf button:

```python
import MayaQuickbar
MayaQuickbar.show()
```

To launch automatically when Maya starts, optionally add this to your `userSetup.py`:

```python
import maya.cmds as cmds
cmds.evalDeferred("import MayaQuickbar; MayaQuickbar.show()", lowestPriority=True)
```

> [!NOTE]
> Requires Maya 2025 or newer (PySide6). Your presets live in `MayaQuickbar_prefs` and are preserved across reinstalls and uninstalls.

## Adding Buttons & Pick from Maya

1. Click <kbd>New</kbd> (or choose **… > Pick tool from Maya...**).
2. Click <kbd>Pick from Maya</kbd>, then click any Maya top menu item, submenu, shelf button, toolbar icon, or Qt plugin menu (including **Zoo Tools** and **mGear**). Press <kbd>Esc</kbd> to cancel picking.
3. Or choose **Python** / **MEL** and enter your own command directly.
4. Set the **Label**, **Heading**, **Colour**, and optional **Tooltip**, then press <kbd>Test</kbd> to try it before clicking <kbd>OK</kbd>.

## Organizing & Editing

- **Left-click** a button to run it; status feedback appears beneath the toolbar.
- **Drag** buttons to reorder them or move them into another heading; **click a heading** to collapse or expand it, and drag headings to rearrange sections.
- **Right-click** a button to **Edit...**, **Duplicate**, change **Colour**, **Move to category**, or **Remove**.
- Use the <kbd>...</kbd> menu to pick 1–4 **Columns**, toggle **Show headings**, **Reload from disk**, or **Clear all buttons**.

## Overlay & Panel Options

| Option | Description |
| --- | --- |
| **Overlay (see-through background)** | Float Maya Quickbar in a borderless window over the viewport. Set **Overlay background** to **Clear (clicks pass through)** or 25%–100% opacity. |
| **Button drop shadows** | Enabled by default in overlay mode to keep floating buttons crisp and readable over bright or busy viewports. |
| **Fade mode** | Automatically fades a floating or overlay bar out when the cursor leaves it, and brings it straight back on hover. |
| **Open at cursor** | Centers a floating or overlay bar right under the mouse pointer whenever you summon it with a hotkey. |
| **Raise open panels** | Buttons that open a Maya `workspaceControl` learn that panel automatically and raise it on later clicks instead of duplicating it. |
| **Shelf launcher** | Choose **… > Add a button to the shelf** anytime to add or refresh the Maya Quickbar button on your active shelf. |

## Hotkeys

Choose **… > Hotkeys...** to register the runtime commands and open Maya's Hotkey Editor. Set **Edit Hotkeys For** to **Custom Scripts > Maya Quickbar**:

| Runtime Command | Action |
| --- | --- |
| `MayaQuickbarShowHide` | Show or hide Maya Quickbar (pairs great with **Open at cursor**). |
| `MayaQuickbarOverlay` | Toggle between the borderless overlay and the dockable Maya panel. |

## Presets & Settings

Your buttons and layout preferences are stored in your Maya user preferences under `MayaQuickbar_prefs` (shared across Maya versions; existing `MayaShortcuts_prefs` are migrated automatically on first run).

- **Export preset...** — save your buttons and layout settings to a portable `.json` file.
- **Import preset...** — replace your current preset or append new buttons; your existing preset is always backed up under `MayaQuickbar_prefs/backups` first.
- **Open my settings folder** — jump straight to `MayaQuickbar_prefs` in Explorer.

For a quick diagnostic summary in Maya's Script Editor:

```python
import MayaQuickbar
MayaQuickbar.diagnose()
```

---

<p align="center">© 2026 Maya Quickbar</p>
