"""Run the MEL and Python commands saved on shortcut buttons."""

import maya.cmds as cmds

from . import config


def controls():
    try:
        return set(cmds.lsUI(type="workspaceControl", long=False) or [])
    except Exception:
        return set()


def control_visible(name):
    try:
        return bool(cmds.workspaceControl(name, query=True, exists=True)
                    and cmds.workspaceControl(name, query=True, visible=True))
    except Exception:
        return False


def raise_control(name):
    try:
        if not cmds.workspaceControl(name, query=True, exists=True):
            return False
        cmds.workspaceControl(name, edit=True, visible=True, restore=True)
    except Exception:
        return False
    try:
        import maya.OpenMayaUI as omui
        from . import qtcompat as qt
        pointer = omui.MQtUtil.findControl(name)
        if pointer:
            widget = qt.wrapInstance(int(pointer), qt.QtWidgets.QWidget)
            window = qt.call(widget, "window", default=None)
            for target in (window, widget):
                qt.call(target, "raise_")
                qt.call(target, "activateWindow")
    except Exception:
        pass
    return control_visible(name)


def _new_control(before):
    appeared = sorted(controls() - before)
    return appeared[0] if len(appeared) == 1 else ""


def _clean_action_label(text):
    return (text or "").split("\t", 1)[0].replace("&", "").strip()


def _iter_menu_actions(menu, trail, visited):
    from . import qtcompat as qt

    if not isinstance(menu, qt.QtWidgets.QMenu) or not qt.alive(menu):
        return
    key = id(menu)
    if key in visited:
        return
    visited.add(key)

    title = _clean_action_label(menu.title() or menu.windowTitle() or "")
    current_trail = trail + ((title,) if title else ())
    for action in menu.actions():
        if action is None or not qt.alive(action) or action.isSeparator():
            continue
        sub = action.menu()
        if sub is not None:
            yield from _iter_menu_actions(sub, current_trail, visited)
        else:
            yield action, current_trail


def find_menu_action(object_name="", menu_path=(), label=""):
    """Find a live Qt QAction inside Maya's menus by objectName and/or menu path."""
    from . import qtcompat as qt

    target_name = (object_name or "").strip()
    target_path = tuple(_clean_action_label(p) for p in (menu_path or ()) if p)
    target_label = _clean_action_label(label or "")
    if not target_name and not target_label:
        return None

    roots = list(qt.QtWidgets.QApplication.topLevelWidgets())
    try:
        import maya.OpenMayaUI as omui

        ptr = omui.MQtUtil.mainWindow()
        main_win = qt.wrapInstance(int(ptr), qt.QtWidgets.QWidget) if ptr else None
        if main_win is not None and main_win not in roots:
            roots.insert(0, main_win)
    except Exception:
        pass

    visited = set()
    best = None
    best_score = 0

    def _check(action, trail):
        nonlocal best, best_score
        act_name = (action.objectName() or "").strip()
        act_label = _clean_action_label(action.text() or "")
        name_ok = bool(target_name and act_name == target_name)
        label_ok = bool(target_label and act_label == target_label)
        path_ok = bool(target_path and trail == target_path)
        if not name_ok and not (path_ok and label_ok):
            return
        score = (4 if name_ok else 0) + (2 if path_ok else 0) + (1 if label_ok else 0)
        if score > best_score:
            best_score = score
            best = action

    for root in roots:
        if not qt.alive(root):
            continue
        bars = [root] if isinstance(root, qt.QtWidgets.QMenuBar) else []
        try:
            bars.extend(root.findChildren(qt.QtWidgets.QMenuBar))
        except Exception:
            pass
        for bar in bars:
            if not qt.alive(bar):
                continue
            for top_action in bar.actions():
                sub = top_action.menu() if top_action is not None else None
                if sub is not None:
                    for action, trail in _iter_menu_actions(sub, (), visited):
                        _check(action, trail)
        if isinstance(root, qt.QtWidgets.QMenu):
            for action, trail in _iter_menu_actions(root, (), visited):
                _check(action, trail)

    return best


def trigger_menu_action(object_name="", menu_path=(), label=""):
    """Trigger a live Maya Qt menu QAction (e.g. Zoo Tools or pure-Qt plugin menus)."""
    action = find_menu_action(object_name=object_name, menu_path=menu_path, label=label)
    if action is None:
        desc = " > ".join(list(menu_path or ()) + ([label] if label else [])) or object_name
        raise RuntimeError(f"Menu action not found: {desc}")
    action.trigger()
    return True


def run(record, raise_if_open=True):
    """Run a shortcut and return ``(ok, message)``."""
    original = record if isinstance(record, dict) else {}
    record = config.normalise(record)
    command = record["command"].strip()
    if not command:
        return False, "No command set."

    stored = record.get("workspace_control") or ""
    if raise_if_open and stored and raise_control(stored):
        return True, f"Raised {stored}"

    before = controls()
    try:
        if record["kind"] == config.KIND_MEL:
            import maya.mel as mel
            mel.eval(command)
            success = "ran MEL"
        else:
            exec(command, {"__name__": "__main__"})
            success = "ran Python"
    except Exception as error:
        return False, str(error) or "The command failed."

    learned = _new_control(before)
    if learned:
        original["workspace_control"] = learned
        return True, f"Opened {learned}"
    return True, success
