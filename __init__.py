"""Maya Quickbar.

A customizable bar of buttons for MEL and Python commands.

    import MayaQuickbar
    MayaQuickbar.show()          # open the bar
    MayaQuickbar.help()          # the illustrated help page, in a browser
    MayaQuickbar.add_to_shelf()  # a launcher on the shelf you have open

Nothing here installs itself or edits a file it did not create. To have the bar
open with Maya, add this to your own userSetup.py:

    import maya.cmds as cmds
    cmds.evalDeferred("import MayaQuickbar; MayaQuickbar.show()", lowestPriority=True)

Note for maintainers: nothing in this module may share a name with a submodule.
``from . import x`` rebinds ``x`` on the package, so a function called ``config``
would be silently replaced by ``config.py`` the first time it was imported.
"""

__version__ = "1.0.0"

__all__ = [
    "show", "close", "help", "add_to_shelf", "shortcuts", "reset", "diagnose",
    "export_preset", "import_preset", "export_bar", "import_bar",
    "settings_folder",
]


def show():
    """Open, or bring forward, Maya Quickbar."""
    from . import ui
    return ui.show()


def help():
    """Open HELP.html in the default browser, from wherever this package lives.

    Returns the path, or None when the file is not beside the package -- which
    means a partial sync, since the help file ships with the tool.
    """
    import webbrowser

    from . import config

    path = config.PACKAGE_DIR / "HELP.html"
    if not path.is_file():
        import maya.cmds as cmds
        cmds.warning(f"The help file is not at {path}. Sync the tool folder.")
        return None
    webbrowser.open(path.as_uri())
    return path


def close():
    from . import ui
    return ui.close()


def add_to_shelf():
    """Put a launcher for the bar on the shelf that is open. ``(ok, message)``."""
    from . import shelf
    return shelf.add_to_shelf()


def shortcuts():
    """The saved shortcut records."""
    from . import config
    return config.load_shortcuts()


def export_preset(path):
    """Write your buttons and panel settings to ``path``. Returns the path.

        MayaQuickbar.export_preset("//some/share/me.json")
    """
    from . import config
    return config.write_bundle(path)


def import_preset(path, replace=True):
    """Load a preset written by ``export_preset``. Returns ``(added, backup path)``.

    The preset you have now is saved under ``settings_folder()/backups`` first,
    whichever way you import.
    """
    from . import config
    return config.import_bundle(config.read_bundle(path), replace=replace)


export_bar = export_preset
import_bar = import_preset


def settings_folder():
    """Where this artist's buttons and settings are kept."""
    from . import config
    return config.DATA_DIR


def reset():
    """Put the default bar back."""
    from . import config
    return config.reset_shortcuts()


def diagnose():
    """Print Maya Quickbar state."""
    from . import diagnostics
    return diagnostics.report()
