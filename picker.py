"""Capture commands from Maya menus, shelf buttons, toolbar icons, and tools."""

from __future__ import annotations

import ast
import ctypes
import functools
import inspect
import sys
import textwrap
from typing import Any

import maya.cmds as cmds
import maya.OpenMaya as om
import maya.OpenMayaUI as omui
import shiboken6

from . import commands
from . import config
from . import qtcompat as qt

#: Maya UI object names belonging to this tool, ignored while picking.
_OWN_NAMES = frozenset({
    "MayaShortcutsPanel",
    "MayaShortcutsOverlay",
    "MayaShortcutsWorkspaceControl",
})

#: Echoed Script Editor lines that are Maya UI bookkeeping rather than tools.
_ECHO_NOISE_PREFIXES = (
    "scriptEditorInfo",
    "refresh",
    "updateAE",
    "autoUpdateAttrEd",
    "toolPropertyShow",
    "updateObjectSelectionMasks",
    "dR_update",
    "checkBox -e",
    "iconTextCheckBox -e",
    "symbolCheckBox -e",
    "button -e",
    "menuItem -e",
)

#: Maya control types that expose a command (and optional sourceType/label).
_COMMAND_CONTROLS = (
    ("shelfButton", ("command",), True, ("imageOverlayLabel", "label")),
    ("iconTextButton", ("command",), True, ("label",)),
    ("iconTextCheckBox", ("command", "onCommand", "changeCommand"), True, ("label",)),
    ("symbolButton", ("command",), False, ()),
    ("symbolCheckBox", ("command", "onCommand", "changeCommand"), False, ()),
    ("button", ("command",), False, ("label",)),
)


def _left_mouse_down() -> bool:
    if sys.platform == "win32":
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
    return bool(qt.QtGui.QGuiApplication.mouseButtons() & qt.LEFT_BUTTON)


def _escape_down() -> bool:
    if sys.platform == "win32":
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
    return False


def _cpp_ptr(obj) -> int | None:
    if not isinstance(obj, qt.QtCore.QObject) or not qt.alive(obj):
        return None
    try:
        ptr = shiboken6.getCppPointer(obj)
        return int(ptr[0]) if ptr else None
    except Exception:
        return None


def _maya_candidates(obj) -> list[str]:
    """Return candidate Maya UI names for a live QObject (QWidget or QAction)."""
    ptr = _cpp_ptr(obj)
    if not ptr:
        return []
    candidates = []
    try:
        full_name = omui.MQtUtil.fullName(ptr) or ""
        if full_name.strip("|"):
            candidates.append(full_name)
    except Exception:
        pass

    try:
        obj_name = obj.objectName() or ""
    except Exception:
        obj_name = ""
    if obj_name and not obj_name.startswith("qt_") and obj_name not in candidates:
        candidates.append(obj_name)
    return candidates


def _safe_query(cmd_fn, name: str, flag: str, default: Any = "") -> Any:
    try:
        value = cmd_fn(name, query=True, **{flag: True})
        return default if value is None else value
    except Exception:
        return default


def _clean_label(text: str) -> str:
    base = (text or "").split("\t", 1)[0]
    return base.replace("&", "").strip()


def _infer_kind(cmd: str, explicit: Any = "") -> str:
    """Determine MEL vs Python from Maya's sourceType or command syntax."""
    if isinstance(explicit, str):
        low = explicit.strip().lower()
        if low == "python":
            return config.KIND_PYTHON
        if low == "mel":
            return config.KIND_MEL

    stripped = textwrap.dedent(cmd or "").strip()
    if not stripped:
        return config.KIND_MEL
    try:
        tree = ast.parse(stripped)
    except SyntaxError:
        return config.KIND_MEL

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Attribute)):
            return config.KIND_PYTHON
        if isinstance(node, ast.Call):
            # MEL uses python("...") to invoke Python from MEL.
            if isinstance(node.func, ast.Name) and node.func.id == "python":
                return config.KIND_MEL
            return config.KIND_PYTHON
    return config.KIND_MEL


def _callable_to_python(fn: Any) -> str:
    """Best-effort conversion of a Python callable (from menuItem/shelfButton) to code."""
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = {}
    if isinstance(fn, functools.partial) or (hasattr(fn, "func") and hasattr(fn, "args")):
        args = getattr(fn, "args", ()) or ()
        kwargs = getattr(fn, "keywords", None) or getattr(fn, "kwargs", None) or {}
        fn = fn.func

    simple = (str, int, float, bool, type(None))
    simple_args = all(isinstance(a, simple) for a in args) and all(isinstance(v, simple) for v in kwargs.values())
    arg_str = ", ".join([repr(a) for a in args] + [f"{k}={v!r}" for k, v in kwargs.items()])

    if inspect.ismethod(fn) and isinstance(fn.__self__, type) and simple_args:
        cls = fn.__self__
        mod = getattr(cls, "__module__", "") or ""
        qual = getattr(cls, "__qualname__", "") or ""
        if mod and qual and "<locals>" not in qual:
            return f"import {mod}\n{mod}.{qual}.{fn.__name__}({arg_str})"

    mod = getattr(fn, "__module__", "") or ""
    qual = getattr(fn, "__qualname__", "") or ""
    if mod and qual and "<locals>" not in qual and "<lambda>" not in qual and not inspect.ismethod(fn):
        if simple_args:
            return f"import {mod}\n{mod}.{qual}({arg_str})"

    try:
        src = textwrap.dedent(inspect.getsource(fn)).strip()
    except Exception:
        return ""

    if "<lambda>" in qual:
        try:
            tree = ast.parse(src)
            target_line = getattr(getattr(fn, "__code__", None), "co_firstlineno", None)
            lambdas = [n for n in ast.walk(tree) if isinstance(n, ast.Lambda)]
            chosen = lambdas[0] if len(lambdas) == 1 else next(
                (n for n in lambdas if getattr(n, "lineno", None) == target_line),
                lambdas[0] if lambdas else None,
            )
            if chosen is not None:
                return ast.unparse(chosen.body)
        except Exception:
            pass

    if src and not src.startswith("def "):
        return src
    if src.startswith("def ") and not getattr(fn, "__closure__", None):
        try:
            tree = ast.parse(src)
            if tree.body and isinstance(tree.body[0], ast.FunctionDef):
                body = [ast.unparse(stmt) for stmt in tree.body[0].body]
                if body:
                    return "\n".join(body)
        except Exception:
            pass
    return ""


def _record_from_maya(label: str, cmd: Any, source_type: Any, tooltip: str) -> dict | None:
    kind = _infer_kind("", source_type) if isinstance(source_type, str) and source_type.strip() else ""
    if callable(cmd):
        cmd_text = _callable_to_python(cmd)
        if not cmd_text:
            return None
        kind = config.KIND_PYTHON
    elif isinstance(cmd, str) and cmd.strip():
        cmd_text = cmd.strip()
        if not kind:
            kind = _infer_kind(cmd_text)
    else:
        return None

    clean_tip = (tooltip or "").strip()
    clean_lbl = _clean_label(label)
    if not clean_lbl and clean_tip:
        clean_lbl = clean_tip.splitlines()[0][:32]
    return {
        "label": clean_lbl,
        "kind": kind,
        "command": cmd_text,
        "tooltip": clean_tip,
    }


def _menu_children(menu_name: str) -> list[str]:
    """Return full Maya paths of direct menuItems under a menu or submenu."""
    menu_cmd = getattr(cmds, "menu", None)
    if menu_cmd is not None:
        items = _safe_query(menu_cmd, menu_name, "itemArray", [])
        if isinstance(items, (list, tuple)) and items:
            return [f"{menu_name}|{item}" for item in items]

    # Submenus are menuItems rather than menus, so cmds.menu(..., itemArray=True)
    # returns nothing for them; filter lsUI paths by the known menu prefix.
    prefix = f"{menu_name}|"
    try:
        all_items = cmds.lsUI(menuItems=True, long=True) or []
    except Exception:
        return []
    return [m for m in all_items if m.startswith(prefix) and "|" not in m[len(prefix):]]


def _is_maya_menu(name: str) -> bool:
    if not name:
        return False
    try:
        if hasattr(cmds, "menu") and cmds.menu(name, query=True, exists=True):
            return True
    except Exception:
        pass
    try:
        if hasattr(cmds, "menuItem") and cmds.menuItem(name, query=True, exists=True):
            return True
    except Exception:
        pass
    return False


def _find_menu_item_from_snapshot(
    menu_candidates: list[str],
    action_candidates: list[str],
    action_name: str,
    target_label: str,
    menu_titles: list[str] | None = None,
) -> str:
    """Resolve Maya's menuItem path after the popup closes."""
    for candidate in action_candidates:
        try:
            if cmds.menuItem(candidate, query=True, exists=True):
                return candidate
        except Exception:
            pass

    menu_name = ""
    for candidate in menu_candidates:
        if _is_maya_menu(candidate):
            menu_name = candidate
            break

    if not menu_name and menu_titles:
        for title in menu_titles:
            try:
                for candidate in cmds.lsUI(menus=True, long=True) or []:
                    if _clean_label(_safe_query(cmds.menu, candidate, "label", "")) == title:
                        menu_name = candidate
                        break
            except Exception:
                pass
            if menu_name:
                break

    if menu_name and action_name:
        joined = f"{menu_name}|{action_name}"
        try:
            if cmds.menuItem(joined, query=True, exists=True):
                return joined
        except Exception:
            pass

    if menu_name and target_label:
        for full in _menu_children(menu_name):
            if _clean_label(_safe_query(cmds.menuItem, full, "label", "")) == target_label:
                return full
    return ""


def _runtime_command_fallback(cmd_fn, full_name: str) -> tuple[str, str]:
    rtc = _safe_query(cmd_fn, full_name, "runTimeCommand", "")
    if not isinstance(rtc, str) or not rtc.strip():
        return "", ""
    rtc = rtc.strip()
    try:
        if cmds.runTimeCommand(rtc, query=True, exists=True):
            cmd = cmds.runTimeCommand(rtc, query=True, command=True) or ""
            lang = cmds.runTimeCommand(rtc, query=True, commandLanguage=True) or "mel"
            if isinstance(cmd, str) and cmd.strip():
                return cmd.strip(), lang
    except Exception:
        pass
    return f"{rtc};", "mel"


def _inspect_menu_item_path(full_name: str, fallback_label: str = "") -> tuple[dict, str] | None:
    if not full_name or not hasattr(cmds, "menuItem"):
        return None
    cmd = _safe_query(cmds.menuItem, full_name, "command", "")
    source_type = _safe_query(cmds.menuItem, full_name, "sourceType", "")
    if not (callable(cmd) or (isinstance(cmd, str) and cmd.strip())):
        cmd, source_type = _runtime_command_fallback(cmds.menuItem, full_name)
    label = _safe_query(cmds.menuItem, full_name, "label", "") or fallback_label
    tooltip = _safe_query(cmds.menuItem, full_name, "annotation", "")
    record = _record_from_maya(label, cmd, source_type, tooltip)
    return (record, "menu item") if record else None


def inspect_action(menu, action) -> tuple[dict, str] | None:
    """Extract a command record from a QMenu QAction, if Maya owns it."""
    if menu is None or action is None or not hasattr(cmds, "menuItem"):
        return None
    menu_candidates = _maya_candidates(menu)
    if hasattr(action, "parent"):
        parent = action.parent()
        if isinstance(parent, qt.QtWidgets.QWidget) and parent is not menu:
            menu_candidates = _maya_candidates(parent) + menu_candidates
    try:
        action_name = action.objectName() or ""
    except Exception:
        action_name = ""
    try:
        label = _clean_label(action.text() or "")
    except Exception:
        label = ""
    full_name = _find_menu_item_from_snapshot(
        menu_candidates,
        _maya_candidates(action),
        action_name,
        label,
    )
    return _inspect_menu_item_path(full_name, label)


def _inspect_single_widget(widget, full_name: str) -> tuple[dict, str] | None:
    try:
        if cmds.toolButton(full_name, query=True, exists=True):
            tool = _safe_query(cmds.toolButton, full_name, "tool", "")
            if isinstance(tool, str) and tool.strip():
                title = _safe_query(cmds.contextInfo, tool, "title", "") or tool
                ann = _safe_query(cmds.toolButton, full_name, "annotation", "")
                return ({
                    "label": _clean_label(title),
                    "kind": config.KIND_MEL,
                    "command": f"setToolTo {tool.strip()};",
                    "tooltip": (ann or "").strip(),
                }, "tool button")
    except Exception:
        pass

    for ctrl_type, cmd_flags, has_source_type, label_flags in _COMMAND_CONTROLS:
        cmd_fn = getattr(cmds, ctrl_type, None)
        if cmd_fn is None:
            continue
        try:
            if not cmd_fn(full_name, query=True, exists=True):
                continue
        except Exception:
            continue

        cmd: Any = ""
        for flag in cmd_flags:
            candidate = _safe_query(cmd_fn, full_name, flag, "")
            if callable(candidate) or (isinstance(candidate, str) and candidate.strip()):
                cmd = candidate
                break

        source_type = _safe_query(cmd_fn, full_name, "sourceType", "") if has_source_type else ""
        if not cmd and ctrl_type == "shelfButton":
            cmd, source_type = _runtime_command_fallback(cmd_fn, full_name)
        if not cmd:
            continue

        label = ""
        for flag in label_flags:
            candidate = _safe_query(cmd_fn, full_name, flag, "")
            if isinstance(candidate, str) and candidate.strip():
                label = candidate
                break
        if not label and hasattr(widget, "text"):
            try:
                label = widget.text() or ""
            except Exception:
                label = ""
        tooltip = _safe_query(cmd_fn, full_name, "annotation", "")
        if not tooltip and hasattr(widget, "toolTip"):
            try:
                tooltip = widget.toolTip() or ""
            except Exception:
                tooltip = ""

        record = _record_from_maya(label, cmd, source_type, tooltip)
        if record:
            return record, ctrl_type
    return None


def inspect_widget(widget) -> tuple[dict, str] | None:
    """Walk up from ``widget`` to find the enclosing Maya command control."""
    current = widget
    for _ in range(8):
        if not isinstance(current, qt.QtWidgets.QWidget) or not qt.alive(current):
            break
        for candidate in _maya_candidates(current):
            found = _inspect_single_widget(current, candidate)
            if found is not None:
                return found
        if isinstance(current, qt.QtWidgets.QToolButton):
            try:
                default_action = current.defaultAction()
            except Exception:
                default_action = None
            if default_action is not None:
                found = inspect_action(current, default_action)
                if found is not None:
                    return found
        current = current.parentWidget()
    return None


_ECHO_PYTHON_OUTPUT_PREFIXES = (
    "# Warning:",
    "# Error:",
    "# Result:",
    "# Traceback",
    "#   File ",
)


def _clean_echo(chunk: str) -> str:
    """Drop Maya comments, Script Editor prefixes, and UI noise, keeping indentation."""
    kept = []
    for raw in (chunk or "").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("//"):
            continue
        if any(stripped.startswith(prefix) for prefix in _ECHO_PYTHON_OUTPUT_PREFIXES):
            continue
        if any(stripped.startswith(prefix) for prefix in _ECHO_NOISE_PREFIXES):
            continue
        kept.append(raw.rstrip())
    return textwrap.dedent("\n".join(kept)).strip()


class _EchoSession:
    """Temporarily captures echoed Maya commands around a single click.

    Uses ``MCommandMessage.addCommandCallback`` so capture works even when the
    Script Editor has never been opened, with ``cmdScrollFieldReporter`` as a
    fallback.
    """

    def __init__(self):
        self._active = False
        self._was_echo = False
        self._cb_id = None
        self._messages: list[str] = []
        self._offsets: dict[str, int] = {}

    def _on_command(self, message, _msg_type, _client_data=None) -> None:
        if self._active and isinstance(message, str) and message.strip():
            self._messages.append(message)

    def reset(self) -> None:
        """Clear buffered messages right as a new target click begins."""
        self._messages = []
        for reporter in list(self._offsets):
            text = _safe_query(cmds.cmdScrollFieldReporter, reporter, "text", "")
            self._offsets[reporter] = len(text) if isinstance(text, str) else 0

    def begin(self) -> None:
        if self._active:
            return
        self._active = True
        self._messages = []
        try:
            self._was_echo = bool(cmds.scriptEditorInfo(query=True, echoAllCommands=True))
        except Exception:
            self._was_echo = False

        try:
            self._cb_id = om.MCommandMessage.addCommandCallback(self._on_command)
        except Exception:
            self._cb_id = None

        self._offsets = {}
        try:
            reporters = cmds.lsUI(type="cmdScrollFieldReporter") or []
        except Exception:
            reporters = []
        for reporter in reporters:
            text = _safe_query(cmds.cmdScrollFieldReporter, reporter, "text", "")
            self._offsets[reporter] = len(text) if isinstance(text, str) else 0

        if not self._was_echo:
            try:
                cmds.scriptEditorInfo(echoAllCommands=True)
            except Exception:
                pass

    def finish(self) -> str:
        if not self._active:
            return ""
        self._active = False

        if self._cb_id is not None:
            try:
                om.MMessage.removeCallback(self._cb_id)
            except Exception:
                pass
            self._cb_id = None

        try:
            if not self._was_echo:
                cmds.scriptEditorInfo(echoAllCommands=False)
        except Exception:
            pass

        if self._messages:
            cleaned = _clean_echo("\n".join(self._messages))
            self._messages = []
            self._offsets = {}
            if cleaned:
                return cleaned
        self._messages = []

        chunks = []
        for reporter, offset in self._offsets.items():
            text = _safe_query(cmds.cmdScrollFieldReporter, reporter, "text", "")
            if isinstance(text, str) and len(text) > offset:
                cleaned = _clean_echo(text[offset:])
                if cleaned:
                    chunks.append(cleaned)
        self._offsets = {}
        return "\n".join(chunks)


class MayaPicker(qt.QtCore.QObject):
    """Watch the next click in Maya and extract its command, tool context, or panel."""

    def __init__(self, owner_window, on_picked, on_status=None, on_cancelled=None, parent=None):
        super().__init__(parent or owner_window)
        self._owner_window = owner_window
        self._on_picked = on_picked
        self._on_status = on_status
        self._on_cancelled = on_cancelled
        self._active = False
        self._armed = False
        self._cursor_set = False
        self._direct = None
        self._menu_snapshot = None
        self._ctx_before = ""
        self._controls_before: set[str] = set()
        self._hint_label = ""
        self._hint_tooltip = ""
        self._echo = _EchoSession()
        self._timer = qt.QtCore.QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._poll_escape)

    def is_active(self) -> bool:
        return self._active

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._armed = False
        self._direct = None
        self._menu_snapshot = None
        self._echo.begin()
        app = qt.QtWidgets.QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        qt.QtWidgets.QApplication.setOverrideCursor(
            qt.QtGui.QCursor(qt.QtCore.Qt.CursorShape.CrossCursor))
        self._cursor_set = True
        self._timer.start()

    def stop(self) -> None:
        if not self._active:
            return
        self._active = False
        self._armed = False
        self._menu_snapshot = None
        self._timer.stop()
        app = qt.QtWidgets.QApplication.instance()
        if app is not None:
            try:
                app.removeEventFilter(self)
            except Exception:
                pass
        self._echo.finish()
        if self._cursor_set:
            self._cursor_set = False
            qt.QtWidgets.QApplication.restoreOverrideCursor()

    def eventFilter(self, watched, event) -> bool:
        if not self._active:
            return False
        etype = event.type()
        if etype == qt.QtCore.QEvent.Type.KeyPress:
            try:
                if event.key() == qt.QtCore.Qt.Key.Key_Escape:
                    self.stop()
                    if self._on_cancelled:
                        self._on_cancelled()
                    return False
            except Exception:
                pass
            return False

        if etype == qt.QtCore.QEvent.Type.MouseButtonPress:
            try:
                if event.button() != qt.LEFT_BUTTON:
                    return False
                pos = event.globalPosition().toPoint()
            except Exception:
                return False
            self._arm_at(pos, watched)
        elif etype == qt.QtCore.QEvent.Type.MouseButtonRelease:
            try:
                if event.button() != qt.LEFT_BUTTON:
                    return False
            except Exception:
                return False
            if self._armed:
                self._armed = False
                qt.QtCore.QTimer.singleShot(150, self._complete_capture)
        return False

    def _is_own_ui(self, widget) -> bool:
        current = widget
        while current is not None and qt.alive(current):
            if current is self._owner_window or current.objectName() in _OWN_NAMES:
                return True
            current = current.parentWidget()
        return False

    @staticmethod
    def _is_navigation_widget(widget) -> bool:
        current = widget
        while current is not None and qt.alive(current):
            if isinstance(current, qt.QtWidgets.QMenu):
                return False
            if isinstance(current, (qt.QtWidgets.QMenuBar,
                                    qt.QtWidgets.QTabBar,
                                    qt.QtWidgets.QScrollBar,
                                    qt.QtWidgets.QSizeGrip)):
                return True
            current = current.parentWidget()
        return False

    def _begin_capture(self, direct, menu_snapshot, label: str, tooltip: str) -> None:
        self._armed = True
        self._direct = direct
        self._menu_snapshot = menu_snapshot
        self._hint_label = label
        self._hint_tooltip = tooltip
        try:
            self._ctx_before = cmds.currentCtx() or ""
        except Exception:
            self._ctx_before = ""
        self._controls_before = commands.controls()
        self._echo.reset()

    def _arm_at(self, pos, watched=None) -> None:
        widget = watched if isinstance(watched, qt.QtWidgets.QWidget) and qt.alive(watched) else None
        if widget is None:
            widget = qt.QtWidgets.QApplication.widgetAt(pos)
        if widget is None or not qt.alive(widget):
            popup = qt.QtWidgets.QApplication.activePopupWidget()
            if isinstance(popup, qt.QtWidgets.QWidget) and qt.alive(popup):
                widget = popup
            else:
                self._begin_capture(None, None, "", "")
                return

        if self._is_own_ui(widget) or self._is_navigation_widget(widget):
            return

        menu_widget = widget
        if not isinstance(menu_widget, qt.QtWidgets.QMenu):
            parent = widget.parentWidget()
            if isinstance(parent, qt.QtWidgets.QMenu) and qt.alive(parent):
                menu_widget = parent

        if isinstance(menu_widget, qt.QtWidgets.QMenu):
            action = menu_widget.actionAt(menu_widget.mapFromGlobal(pos))
            if action is not None and (action.isSeparator() or action.menu() is not None or not action.isEnabled()):
                return
            action_name = ""
            label = ""
            tooltip = ""
            if action is not None:
                try:
                    action_name = action.objectName() or ""
                except Exception:
                    pass
                try:
                    label = _clean_label(action.text() or "")
                except Exception:
                    pass
                try:
                    tooltip = (action.toolTip() or "").strip()
                except Exception:
                    pass

            menu_candidates = _maya_candidates(menu_widget)
            menu_titles = []
            for attr in ("title", "windowTitle"):
                try:
                    t = _clean_label(getattr(menu_widget, attr)() or "")
                except Exception:
                    t = ""
                if t and t not in menu_titles:
                    menu_titles.append(t)

            if action is not None and hasattr(action, "parent"):
                parent = action.parent()
                if isinstance(parent, qt.QtWidgets.QWidget) and parent is not menu_widget:
                    menu_candidates = _maya_candidates(parent) + menu_candidates

            # Defer Maya menuItem queries until after the popup closes.
            snapshot = (
                menu_candidates,
                _maya_candidates(action) if action is not None else [],
                action_name,
                label,
                menu_titles,
            )
            self._begin_capture(None, snapshot, label, tooltip)
            return

        label = ""
        if hasattr(widget, "text"):
            try:
                label = _clean_label(widget.text() or "")
            except Exception:
                pass
        tooltip = ""
        if hasattr(widget, "toolTip"):
            try:
                tooltip = (widget.toolTip() or "").strip()
            except Exception:
                pass
        self._begin_capture(inspect_widget(widget), None, label, tooltip)

    def _poll_escape(self) -> None:
        if not self._active:
            return
        if _escape_down():
            self.stop()
            if self._on_cancelled:
                self._on_cancelled()

    def _complete_capture(self) -> None:
        if not self._active:
            return
        echoed = self._echo.finish()

        direct = self._direct
        snapshot = self._menu_snapshot
        self._direct = None
        self._menu_snapshot = None

        if direct is None and snapshot is not None:
            menu_candidates, action_candidates, action_name, label, menu_titles = snapshot
            full_name = _find_menu_item_from_snapshot(
                menu_candidates, action_candidates, action_name, label, menu_titles)
            direct = _inspect_menu_item_path(full_name, label)

        try:
            ctx_after = cmds.currentCtx() or ""
        except Exception:
            ctx_after = ""
        appeared = sorted(commands.controls() - self._controls_before)
        learned_control = appeared[0] if len(appeared) == 1 else ""

        result = self._resolve(direct, echoed, ctx_after, learned_control)
        if result is None:
            self._echo.begin()
            if self._on_status:
                label = f" ({self._hint_label})" if self._hint_label else ""
                self._on_status(
                    f"Could not capture command{label} — it may use an internal Python callback. "
                    "Click another item or Esc to cancel."
                )
            return

        record, source = result
        if learned_control and not record.get("workspace_control"):
            record["workspace_control"] = learned_control
        self.stop()
        self._on_picked(record, source)

    def _resolve(self, direct, echoed: str, ctx_after: str, learned_control: str):
        if direct is not None:
            return dict(direct[0]), direct[1]

        if echoed:
            label = self._hint_label or echoed.splitlines()[0][:32]
            return {
                "label": label,
                "kind": _infer_kind(echoed),
                "command": echoed,
                "tooltip": self._hint_tooltip,
            }, "Maya command echo"

        if ctx_after and ctx_after != self._ctx_before:
            title = _safe_query(cmds.contextInfo, ctx_after, "title", "") or ctx_after
            return {
                "label": self._hint_label or _clean_label(title),
                "kind": config.KIND_PYTHON,
                "command": f"import maya.cmds as cmds\ncmds.setToolTo({ctx_after!r})",
                "tooltip": self._hint_tooltip or f"Activate {title}",
            }, "active tool context"

        if learned_control:
            return {
                "label": self._hint_label or learned_control,
                "kind": config.KIND_PYTHON,
                "command": (
                    "import maya.cmds as cmds\n"
                    f"cmds.workspaceControl({learned_control!r}, edit=True, visible=True, restore=True)"
                ),
                "tooltip": self._hint_tooltip,
                "workspace_control": learned_control,
            }, "opened panel"

        return None
