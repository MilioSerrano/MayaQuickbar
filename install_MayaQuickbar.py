"""Drag-and-drop installer / uninstaller for Maya Quickbar.

Drag this file into Maya's viewport from any folder (local drive, cloud drive,
or an unzipped GitHub download) to install, reinstall, or uninstall Maya Quickbar.
Does NOT modify userSetup.py, and always preserves your saved presets in
``MayaQuickbar_prefs``.

Optional artwork (placed in ``icons/`` or beside this script):
- ``MayaQuickbar_splash.png`` / ``MayaQuikbar_splash.png``: centered splash/logo
- ``MayaQuickbar_bg.png``: background image behind the logo banner
"""

from __future__ import annotations

import inspect
import os
import shutil
import sys
import traceback
from pathlib import Path

PACKAGE_NAME = "MayaQuickbar"
TOOL_TITLE = "Maya Quickbar"
SHELF_SIGNATURE = "MayaQuickbar"
HOTKEY_COMMANDS = ("MayaQuickbarShowHide", "MayaQuickbarOverlay")

_IGNORE_DIRS = frozenset({".git", ".github", ".vscode", ".idea", "__pycache__"})
_IGNORE_FILES = frozenset({
    ".gitignore",
    ".gitattributes",
    ".DS_Store",
    "Thumbs.db",
    "install.py",
    "install_MayaShortcuts.py",
    "install_MayaQuickbar.py",
})
_IGNORE_SUFFIXES = (".pyc", ".pyo", ".psd")

_LOGO_FILENAMES = (
    "MayaQuickbar_splash.png",
    "MayaQuikbar_splash.png",
    "MayaQuickbar_logo.png",
    "MayaQuickbar_Icon.png",
    "MayaQuikbar_Icon.png",
)
_BG_FILENAMES = (
    "MayaQuickbar_bg.png",
    "MayaQuikbar_bg.png",
    "MayaQuickbar_background.png",
)


def _norm(path: Path) -> str:
    """Case/separator-normalised path without calling ``resolve()`` on virtual drives."""
    return os.path.normcase(os.path.normpath(os.path.abspath(str(path))))


def _self_dir(dropped_path: str | None = None) -> Path:
    if dropped_path and isinstance(dropped_path, str) and os.path.exists(dropped_path):
        p = Path(os.path.abspath(dropped_path))
        return p if p.is_dir() else p.parent
    raw = globals().get("__file__")
    if not raw:
        raw = inspect.getfile(_self_dir)
    return Path(os.path.abspath(raw)).parent


def _find_package_source(base_dir: Path) -> Path:
    """Locate the package root whether this script is inside or beside it."""
    if (base_dir / "__init__.py").is_file():
        return base_dir
    nested = base_dir / PACKAGE_NAME
    if (nested / "__init__.py").is_file():
        return nested
    raise RuntimeError(
        f"Could not find {PACKAGE_NAME} (__init__.py) in:\n{base_dir}"
    )


def _find_asset(source_dir: Path, names: tuple[str, ...]) -> Path | None:
    search_dirs = (source_dir / "icons", source_dir, source_dir.parent)
    for folder in search_dirs:
        for name in names:
            candidate = folder / name
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                pass
    return None


def _maya_app_dir() -> Path:
    root = ""
    try:
        import maya.cmds as cmds

        root = cmds.internalVar(userAppDir=True) or ""
    except Exception:
        root = ""
    if not root:
        root = os.environ.get("MAYA_APP_DIR") or "~/maya"
    return Path(os.path.abspath(os.path.expanduser(root)))


def _maya_version() -> str:
    try:
        import maya.cmds as cmds

        return str(cmds.about(version=True) or "Maya")
    except Exception:
        return "Maya"


def _maya_main_window():
    try:
        import maya.OpenMayaUI as omui
        from PySide6 import QtWidgets
        from shiboken6 import wrapInstance

        ptr = omui.MQtUtil.mainWindow()
        return wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None
    except Exception:
        return None


def _should_skip(name: str, is_dir: bool) -> bool:
    if is_dir:
        return name in _IGNORE_DIRS
    return name in _IGNORE_FILES or name.endswith(_IGNORE_SUFFIXES)


def _sync_package(source_dir: Path, target_dir: Path) -> None:
    """Copy package files into ``target_dir``, removing stale files safely."""
    if _norm(source_dir) == _norm(target_dir):
        return

    target_dir.mkdir(parents=True, exist_ok=True)
    expected: set[str] = set()

    for root, dirs, files in os.walk(source_dir):
        rel_root = Path(root).relative_to(source_dir)
        dirs[:] = [d for d in dirs if not _should_skip(d, is_dir=True)]
        dest_root = target_dir / rel_root
        dest_root.mkdir(parents=True, exist_ok=True)
        expected.add(_norm(dest_root))

        for filename in files:
            if _should_skip(filename, is_dir=False):
                continue
            src_file = Path(root) / filename
            dst_file = dest_root / filename
            shutil.copy2(src_file, dst_file)
            expected.add(_norm(dst_file))

    for root, dirs, files in os.walk(target_dir, topdown=False):
        for filename in files:
            candidate = Path(root) / filename
            if _norm(candidate) not in expected:
                try:
                    candidate.unlink()
                except OSError:
                    pass
        for dirname in dirs:
            candidate = Path(root) / dirname
            if _norm(candidate) not in expected:
                try:
                    shutil.rmtree(candidate)
                except OSError:
                    pass


def _unload_existing() -> None:
    existing = sys.modules.get(PACKAGE_NAME)
    if existing is not None:
        try:
            existing.close()
        except Exception:
            pass
    for name in list(sys.modules):
        if name == PACKAGE_NAME or name.startswith(f"{PACKAGE_NAME}."):
            del sys.modules[name]


def _other_copies_on_path(target_dir: Path) -> list[Path]:
    target_norm = _norm(target_dir)
    others = []
    for entry in sys.path:
        if not entry:
            continue
        candidate = Path(entry) / PACKAGE_NAME
        try:
            if (candidate / "__init__.py").is_file() and _norm(candidate) != target_norm:
                others.append(candidate)
        except OSError:
            pass
    return others


def _remove_shelf_buttons() -> int:
    removed = 0
    try:
        import maya.cmds as cmds
        import maya.mel as mel

        shelf_top = mel.eval("$_MayaQuickbarTop = $gShelfTopLevel")
        if not shelf_top or not cmds.tabLayout(shelf_top, query=True, exists=True):
            return 0
        for shelf in cmds.tabLayout(shelf_top, query=True, childArray=True) or []:
            if not cmds.shelfLayout(shelf, query=True, exists=True):
                continue
            for child in cmds.shelfLayout(shelf, query=True, childArray=True) or []:
                try:
                    cmd = cmds.shelfButton(child, query=True, command=True) or ""
                    lbl = cmds.shelfButton(child, query=True, label=True) or ""
                except Exception:
                    continue
                if SHELF_SIGNATURE in cmd or lbl == TOOL_TITLE:
                    cmds.deleteUI(child)
                    removed += 1
        if removed:
            mel.eval(f'saveAllShelves "{shelf_top}"')
    except Exception:
        pass
    return removed


def _remove_hotkeys() -> int:
    removed = 0
    try:
        import maya.cmds as cmds

        for name in HOTKEY_COMMANDS:
            if cmds.runTimeCommand(name, query=True, exists=True):
                cmds.runTimeCommand(name, edit=True, delete=True)
                removed += 1
    except Exception:
        pass
    return removed


# ---------------------------------------------------------------------------
# Qt installer dialogs
# ---------------------------------------------------------------------------

_DIALOG_STYLE = """
QDialog#MayaQuickbarInstaller {
    background-color: #3d3d3d;
    color: #eeeeee;
}
QLabel {
    color: #eeeeee;
    background: transparent;
}
QPushButton {
    background-color: #555555;
    color: #eeeeee;
    border: 1px solid #2b2b2b;
    border-radius: 3px;
    padding: 8px 16px;
    font-size: 12px;
}
QPushButton:hover {
    background-color: #636363;
}
QPushButton:pressed {
    background-color: #454545;
}
QPushButton#primaryBtn {
    background-color: #5285a6;
    color: #ffffff;
    font-weight: bold;
    border-color: #3d6985;
}
QPushButton#primaryBtn:hover {
    background-color: #6197ba;
}
QPushButton#primaryBtn:pressed {
    background-color: #426f8c;
}
QPushButton#dangerBtn {
    background-color: #c75a00;
    color: #ffffff;
    font-weight: bold;
    border-color: #994500;
}
QPushButton#dangerBtn:hover {
    background-color: #de6600;
}
QPushButton#dangerBtn:pressed {
    background-color: #a64b00;
}
"""


def _build_banner(logo_path: Path | None, bg_path: Path | None):
    from PySide6 import QtCore, QtGui, QtWidgets

    class _BannerWidget(QtWidgets.QWidget):
        def __init__(self):
            super().__init__()
            self.setFixedHeight(236)
            self._bg = QtGui.QPixmap(str(bg_path)) if bg_path and bg_path.is_file() else None
            self._logo = QtGui.QPixmap(str(logo_path)) if logo_path and logo_path.is_file() else None

            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(16, 8, 16, 8)
            layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

            if self._logo and not self._logo.isNull():
                logo_lbl = QtWidgets.QLabel()
                logo_lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                # Keep 500x220 splashes crisp at 1:1; scale only larger logos or tiny icons.
                if self._logo.width() > 508 or self._logo.height() > 220:
                    scaled = self._logo.scaled(
                        508, 220,
                        QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                        QtCore.Qt.TransformationMode.SmoothTransformation,
                    )
                elif self._logo.width() <= 64 and self._logo.height() <= 64:
                    scaled = self._logo.scaled(
                        72, 72,
                        QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                        QtCore.Qt.TransformationMode.SmoothTransformation,
                    )
                else:
                    scaled = self._logo
                logo_lbl.setPixmap(scaled)
                layout.addWidget(logo_lbl)
                if self._logo.width() <= 64:
                    wordmark = QtWidgets.QLabel(
                        f"<span style='font-size:26px; font-weight:bold; color:#ffffff;'>{TOOL_TITLE}</span>"
                    )
                    wordmark.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                    layout.addWidget(wordmark)
            else:
                wordmark = QtWidgets.QLabel(
                    f"<span style='font-size:28px; font-weight:bold; color:#ffffff;'>{TOOL_TITLE}</span>"
                )
                wordmark.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                layout.addWidget(wordmark)

        def paintEvent(self, event):
            painter = QtGui.QPainter(self)
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            rect = self.rect()
            if self._bg and not self._bg.isNull():
                scaled = self._bg.scaled(
                    rect.size(),
                    QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    QtCore.Qt.TransformationMode.SmoothTransformation,
                )
                x = (scaled.width() - rect.width()) // 2
                y = (scaled.height() - rect.height()) // 2
                painter.drawPixmap(rect, scaled, QtCore.QRect(x, y, rect.width(), rect.height()))
                painter.fillRect(rect, QtGui.QColor(24, 24, 24, 115))
            else:
                grad = QtGui.QLinearGradient(0, 0, 0, rect.height())
                grad.setColorAt(0.0, QtGui.QColor("#333333"))
                grad.setColorAt(1.0, QtGui.QColor("#3d3d3d"))
                painter.fillRect(rect, grad)
            painter.end()

    return _BannerWidget()


def _make_action_dialog(
    installed: bool,
    maya_version: str,
    logo_path: Path | None,
    bg_path: Path | None,
    parent=None,
):
    from PySide6 import QtCore, QtWidgets

    class _ActionDialog(QtWidgets.QDialog):
        def __init__(self):
            super().__init__(parent)
            self.action = "cancel"
            self.setObjectName("MayaQuickbarInstaller")
            self.setWindowTitle(TOOL_TITLE)
            self.setFixedWidth(540)
            self.setStyleSheet(_DIALOG_STYLE)

            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 14)
            layout.setSpacing(10)

            layout.addWidget(_build_banner(logo_path, bg_path))

            title = QtWidgets.QLabel(
                f"<b style='font-size:15px; color:#7cb3d6;'>{TOOL_TITLE}</b>"
            )
            title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(title)

            if installed:
                body = f"Already installed in Maya {maya_version}.<br><br>What would you like to do?"
            else:
                body = f"Ready to install in Maya {maya_version}.<br><br>Install {TOOL_TITLE} into your Maya scripts folder?"
            msg = QtWidgets.QLabel(body)
            msg.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            msg.setWordWrap(True)
            layout.addWidget(msg)

            btn_row = QtWidgets.QHBoxLayout()
            btn_row.setContentsMargins(16, 6, 16, 0)
            btn_row.setSpacing(8)

            primary = QtWidgets.QPushButton("Reinstall" if installed else "Install")
            primary.setObjectName("primaryBtn")
            primary.clicked.connect(lambda: self._choose("reinstall" if installed else "install"))
            btn_row.addWidget(primary, 1)

            if installed:
                uninstall_btn = QtWidgets.QPushButton("Uninstall")
                uninstall_btn.setObjectName("dangerBtn")
                uninstall_btn.clicked.connect(lambda: self._choose("uninstall"))
                btn_row.addWidget(uninstall_btn, 1)

            cancel = QtWidgets.QPushButton("Cancel")
            cancel.clicked.connect(self.reject)
            btn_row.addWidget(cancel, 1)

            layout.addLayout(btn_row)

        def _choose(self, action: str) -> None:
            self.action = action
            self.accept()

    return _ActionDialog()


def _make_completion_dialog(
    window_title: str,
    lines: list[str],
    logo_path: Path | None,
    bg_path: Path | None,
    parent=None,
):
    from PySide6 import QtCore, QtWidgets

    class _CompletionDialog(QtWidgets.QDialog):
        def __init__(self):
            super().__init__(parent)
            self.setObjectName("MayaQuickbarInstaller")
            self.setWindowTitle(window_title)
            self.setFixedWidth(540)
            self.setStyleSheet(_DIALOG_STYLE)

            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 14)
            layout.setSpacing(6)

            layout.addWidget(_build_banner(logo_path, bg_path))

            title = QtWidgets.QLabel(
                f"<b style='font-size:15px; color:#7cb3d6;'>{TOOL_TITLE}</b>"
            )
            title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(title)

            body = QtWidgets.QWidget()
            body_layout = QtWidgets.QVBoxLayout(body)
            body_layout.setContentsMargins(20, 4, 20, 6)
            body_layout.setSpacing(4)
            for line in lines:
                lbl = QtWidgets.QLabel(line)
                lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                lbl.setWordWrap(True)
                body_layout.addWidget(lbl)
            layout.addWidget(body)

            ok_btn = QtWidgets.QPushButton("OK")
            ok_btn.setObjectName("primaryBtn")
            ok_btn.setMinimumWidth(120)
            ok_btn.clicked.connect(self.accept)

            row = QtWidgets.QHBoxLayout()
            row.addStretch(1)
            row.addWidget(ok_btn)
            row.addStretch(1)
            layout.addLayout(row)

    return _CompletionDialog()


def _notify_error(title: str, message: str) -> None:
    try:
        import maya.cmds as cmds

        cmds.confirmDialog(title=title, message=message, button=["OK"], defaultButton="OK")
    except Exception:
        print(f"[{title}] {message}")


# ---------------------------------------------------------------------------
# Install / Uninstall operations
# ---------------------------------------------------------------------------

def install(
    show_dialog: bool = True,
    open_bar: bool = True,
    source_dir: Path | None = None,
) -> Path:
    """Install or reinstall Maya Quickbar into Maya's scripts folder, shelf, and UI."""
    try:
        src = source_dir or _find_package_source(_self_dir())

        try:
            import PySide6  # noqa: F401
        except ImportError as error:
            raise RuntimeError(
                f"{TOOL_TITLE} requires Maya 2025 or newer (PySide6).\n\n"
                f"Import error: {error}"
            ) from error

        scripts_dir = _maya_app_dir() / "scripts"
        target_dir = scripts_dir / PACKAGE_NAME

        _unload_existing()
        _sync_package(src, target_dir)

        scripts_str = str(scripts_dir)
        target_norm = _norm(scripts_dir)
        sys.path[:] = [p for p in sys.path if _norm(Path(p)) != target_norm]
        sys.path.insert(0, scripts_str)

        import MayaQuickbar

        shelf_ok = False
        shelf_msg = ""
        try:
            shelf_ok, shelf_msg = MayaQuickbar.add_to_shelf()
        except Exception as error:
            shelf_msg = f"Could not add a shelf button: {error}"

        if open_bar:
            MayaQuickbar.show()

        others = _other_copies_on_path(target_dir)
        print(f"{TOOL_TITLE} installed from {src} to {target_dir}")
        if shelf_msg:
            print(f"Shelf: {shelf_msg}")

        if show_dialog:
            logo = _find_asset(target_dir, _LOGO_FILENAMES) or _find_asset(src, _LOGO_FILENAMES)
            bg = _find_asset(target_dir, _BG_FILENAMES) or _find_asset(src, _BG_FILENAMES)
            check = "<span style='color:#7cb3d6;'>&#10003;</span>"
            lines = [
                f"Successfully installed in Maya {_maya_version()}!",
                f"<span style='color:#9a9a9a; font-size:10px;'>Location: {target_dir}</span><br>",
                f"{check} Tool files copied",
                f"{check} {shelf_msg}" if shelf_ok else f"<span style='color:#d99a4e;'>!</span> {shelf_msg}",
                f"{check} Presets in MayaQuickbar_prefs preserved",
            ]
            if others:
                lines.append(
                    f"<span style='color:#d99a4e; font-size:10px;'>Note: another copy exists on sys.path: {others[0]}</span>"
                )
            lines.append("<br><i style='font-size:10px; color:#9a9a9a;'>Does NOT modify your userSetup.py</i>")
            dlg = _make_completion_dialog(
                "Installation Complete", lines, logo, bg, parent=_maya_main_window()
            )
            dlg.exec()
        return target_dir
    except Exception as error:
        traceback.print_exc()
        if show_dialog:
            _notify_error(f"{TOOL_TITLE} Install Failed", str(error))
        raise


def uninstall(show_dialog: bool = True, source_dir: Path | None = None) -> Path:
    """Uninstall Maya Quickbar from Maya's scripts folder, shelf, and hotkeys."""
    try:
        scripts_dir = _maya_app_dir() / "scripts"
        target_dir = scripts_dir / PACKAGE_NAME

        src_for_assets = source_dir
        if src_for_assets is None:
            try:
                src_for_assets = _find_package_source(_self_dir())
            except Exception:
                src_for_assets = target_dir
        logo = _find_asset(src_for_assets, _LOGO_FILENAMES)
        bg = _find_asset(src_for_assets, _BG_FILENAMES)

        _unload_existing()
        removed_folder = False
        if target_dir.exists():
            shutil.rmtree(target_dir)
            removed_folder = True

        removed_shelf = _remove_shelf_buttons()
        removed_hotkeys = _remove_hotkeys()

        print(f"{TOOL_TITLE} uninstalled from {target_dir}")
        if show_dialog:
            check = "<span style='color:#7cb3d6;'>&#10003;</span>"
            lines = [
                f"Successfully uninstalled from Maya {_maya_version()}!<br>",
                f"{check} Tool folder removed" if removed_folder else f"{check} Tool folder already absent",
                f"{check} Removed {removed_shelf} shelf button(s)" if removed_shelf else f"{check} No shelf buttons found",
                f"{check} Removed {removed_hotkeys} hotkey command(s)" if removed_hotkeys else f"{check} No hotkey commands found",
                f"<br><i style='font-size:10px; color:#9a9a9a;'>Your saved presets in MayaQuickbar_prefs were kept.</i>",
            ]
            dlg = _make_completion_dialog(
                "Uninstall Complete", lines, logo, bg, parent=_maya_main_window()
            )
            dlg.exec()
        return target_dir
    except Exception as error:
        traceback.print_exc()
        if show_dialog:
            _notify_error(f"{TOOL_TITLE} Uninstall Failed", str(error))
        raise


def onMayaDroppedPythonFile(*args, **_kwargs) -> None:
    """Entry point invoked by Maya when this file is dragged onto the viewport."""
    dropped = args[0] if args and isinstance(args[0], str) else None
    try:
        source_dir = _find_package_source(_self_dir(dropped))
    except Exception as error:
        traceback.print_exc()
        _notify_error(f"{TOOL_TITLE} Install Failed", str(error))
        return

    try:
        import PySide6  # noqa: F401
    except ImportError as error:
        _notify_error(
            f"{TOOL_TITLE} - Unsupported Maya Version",
            f"{TOOL_TITLE} requires Maya 2025 or newer (PySide6).\n\nImport error: {error}",
        )
        return

    target_dir = _maya_app_dir() / "scripts" / PACKAGE_NAME
    installed = (target_dir / "__init__.py").is_file()
    logo = _find_asset(source_dir, _LOGO_FILENAMES)
    bg = _find_asset(source_dir, _BG_FILENAMES)

    dlg = _make_action_dialog(
        installed=installed,
        maya_version=_maya_version(),
        logo_path=logo,
        bg_path=bg,
        parent=_maya_main_window(),
    )
    if dlg.exec() != dlg.DialogCode.Accepted:
        return

    if dlg.action == "uninstall":
        uninstall(show_dialog=True, source_dir=source_dir)
    elif dlg.action in ("install", "reinstall"):
        install(show_dialog=True, open_bar=True, source_dir=source_dir)
