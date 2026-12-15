"""The floating shortcut bar, and the dialogs that fill it."""

import ctypes
import sys
import time
from datetime import datetime

import maya.cmds as cmds
import maya.OpenMayaUI as omui

from . import commands
from . import config
from . import qtcompat as qt
from . import style

CONTROL_NAME = "MayaShortcutsWorkspaceControl"
CONTROL_LABEL = "Maya Shortcuts"

OVERLAY_NAME = "MayaShortcutsOverlay"

_PANEL = None
_OVERLAY = None

_KIND_LABELS = [
    (config.KIND_PYTHON, "Python"),
    (config.KIND_MEL, "MEL"),
]

#: Identifies a drag as one of ours. What is being dragged travels on the panel
#: instead of in the MIME data: drags never leave this process, and a record
#: has to be matched by identity, which bytes cannot carry.
_DRAG_MIME = "application/x-mayashortcuts"


# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------

def fill_color_menu(menu, current, on_pick):
    """Add the colour presets, Custom... and No colour to ``menu``.

    ``on_pick`` receives ``#rrggbb``, or "" for none. Nothing is called when the
    custom picker is cancelled.
    """
    for name, value in style.BUTTON_COLORS:
        action = menu.addAction(style.swatch(value), name)
        action.setCheckable(True)
        action.setChecked(value == current)
        action.triggered.connect(lambda _=False, v=value: on_pick(v))

    menu.addSeparator()

    def custom():
        # Parented past the menus, which are closing as this runs.
        owner = menu
        while isinstance(owner, qt.QtWidgets.QMenu) and owner.parentWidget():
            owner = owner.parentWidget()
        start = qt.QtGui.QColor(current or style.PRIMARY)
        chosen = qt.QtWidgets.QColorDialog.getColor(start, owner, "Button colour")
        if chosen.isValid():
            on_pick(chosen.name())

    menu.addAction(style.swatch(""), "Custom...", custom)
    none = menu.addAction("No colour", lambda: on_pick(""))
    none.setEnabled(bool(current))
    return menu


class ColorField(qt.QtWidgets.QPushButton):
    """A button showing a colour that opens the colour menu when pressed."""

    def __init__(self, color="", parent=None):
        super().__init__(parent)
        self._color = config.clean_color(color)
        self.clicked.connect(self._choose)
        self._show()

    def value(self):
        return self._color

    def _set(self, color):
        self._color = config.clean_color(color)
        self._show()

    def _show(self):
        self.setText(self._color or "None")
        self.setIcon(style.swatch(self._color))
        self.setStyleSheet(style.button_sheet(self._color).replace(
            "#shortcutButton", "") if self._color else "")

    def _choose(self):
        menu = qt.QtWidgets.QMenu(self)
        fill_color_menu(menu, self._color, self._set)
        qt.exec_menu(menu, self.mapToGlobal(self.rect().bottomLeft()))


# ---------------------------------------------------------------------------
# Editing one shortcut
# ---------------------------------------------------------------------------

class EditDialog(qt.QtWidgets.QDialog):
    """Edit a Python or MEL command button."""

    def __init__(self, record, parent=None):
        super().__init__(parent)
        self.setObjectName("MayaShortcutsPanel")
        self.setWindowTitle("Edit shortcut")
        self.setMinimumWidth(380)
        style.apply(self)

        self._record = config.normalise(record)

        self.label_edit = qt.QtWidgets.QLineEdit(self._record["label"])
        self.label_edit.setPlaceholderText("Button label")
        self.kind_box = qt.QtWidgets.QComboBox()
        for value, text in _KIND_LABELS:
            self.kind_box.addItem(text, value)
        index = self.kind_box.findData(self._record["kind"])
        if index >= 0:
            self.kind_box.setCurrentIndex(index)

        top_row = qt.QtWidgets.QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)
        top_row.addWidget(self.label_edit, 1)
        top_row.addWidget(self.kind_box)

        self.command_edit = qt.QtWidgets.QPlainTextEdit(self._record["command"])
        self.command_edit.setPlaceholderText("Enter a MEL or Python command")
        self.command_edit.setMinimumHeight(64)

        self.group_edit = qt.QtWidgets.QLineEdit(self._record["group"])
        self.group_edit.setPlaceholderText(config.CUSTOM_GROUP)
        self.color_field = ColorField(self._record["color"])

        group_row = qt.QtWidgets.QHBoxLayout()
        group_row.setContentsMargins(0, 0, 0, 0)
        group_row.setSpacing(6)
        group_row.addWidget(self.group_edit, 1)
        group_row.addWidget(self.color_field)

        self.tooltip_edit = qt.QtWidgets.QLineEdit(self._record["tooltip"])
        self.tooltip_edit.setPlaceholderText("Optional tooltip")
        self.control_edit = qt.QtWidgets.QLineEdit(self._record["workspace_control"])
        self.control_edit.setPlaceholderText("Learned automatically on first use")

        form = qt.QtWidgets.QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(6)
        form.setHorizontalSpacing(8)
        form.addRow("Label", top_row)
        form.addRow("Command", self.command_edit)
        form.addRow("Heading", group_row)
        form.addRow("Tooltip", self.tooltip_edit)
        form.addRow("Raises panel", self.control_edit)

        self.pick_button = qt.QtWidgets.QPushButton("Pick from Maya")
        test_button = qt.QtWidgets.QPushButton("Test")
        ok_button = qt.QtWidgets.QPushButton("OK")
        ok_button.setDefault(True)
        cancel_button = qt.QtWidgets.QPushButton("Cancel")

        self.pick_button.clicked.connect(self._toggle_pick)
        test_button.clicked.connect(self._test)
        ok_button.clicked.connect(self.accept)
        cancel_button.clicked.connect(self.reject)

        buttons = qt.QtWidgets.QHBoxLayout()
        buttons.setContentsMargins(0, 2, 0, 0)
        buttons.setSpacing(6)
        buttons.addWidget(self.pick_button)
        buttons.addWidget(test_button)
        buttons.addStretch(1)
        buttons.addWidget(ok_button)
        buttons.addWidget(cancel_button)

        self._picker = None

        self.status = qt.QtWidgets.QLabel("")
        self.status.setObjectName("pathLabel")
        self.status.setWordWrap(True)
        self.status.setVisible(False)

        layout = qt.QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        layout.addLayout(form, 1)
        layout.addWidget(self.status)
        layout.addLayout(buttons)
        self.resize(410, 250)
        self.finished.connect(lambda _result: self._stop_pick())

    def _set_status(self, text):
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def result_record(self):
        record = dict(self._record)
        record["label"] = self.label_edit.text().strip()
        record["kind"] = self.kind_box.currentData()
        record["command"] = self.command_edit.toPlainText().strip()
        record["group"] = self.group_edit.text().strip()
        record["tooltip"] = self.tooltip_edit.text().strip()
        record["workspace_control"] = self.control_edit.text().strip()
        record["color"] = self.color_field.value()
        if not record["label"]:
            first_line = record["command"].splitlines()
            record["label"] = first_line[0][:40] if first_line and first_line[0] else "Shortcut"
        return record

    def _test(self):
        ok, message = commands.run(self.result_record(), raise_if_open=False)
        self._set_status(("OK: " if ok else "Failed: ") + message)

    def start_pick(self):
        if self._picker is not None and self._picker.is_active():
            return
        from . import picker
        self._picker = picker.MayaPicker(
            self,
            on_picked=self._on_picked,
            on_status=self._set_status,
            on_cancelled=self._on_pick_cancelled,
            parent=self,
        )
        self._picker.start()
        self.pick_button.setText("Cancel pick")
        self._set_status("Click any Maya menu item, shelf button, or tool (Esc to cancel)...")

    def _stop_pick(self):
        if self._picker is not None:
            self._picker.stop()
        self.pick_button.setText("Pick from Maya")

    def _toggle_pick(self):
        if self._picker is not None and self._picker.is_active():
            self._stop_pick()
            self._set_status("Pick cancelled.")
        else:
            self.start_pick()

    def _on_pick_cancelled(self):
        self._stop_pick()
        self._set_status("Pick cancelled.")

    def _on_picked(self, record, source):
        self._stop_pick()
        index = self.kind_box.findData(record.get("kind"))
        if index >= 0:
            self.kind_box.setCurrentIndex(index)
        self.command_edit.setPlainText(record.get("command") or "")
        if record.get("label"):
            self.label_edit.setText(record["label"])
        if record.get("tooltip"):
            self.tooltip_edit.setText(record["tooltip"])
        if record.get("workspace_control"):
            self.control_edit.setText(record["workspace_control"])
        self._set_status(f"Picked from {source}. Review and click Test or OK.")
        self.raise_()
        self.activateWindow()


# ---------------------------------------------------------------------------
# Dragging
# ---------------------------------------------------------------------------

class _DragStarter:
    """Turns a press-and-move on a widget into a drag of ``payload``.

    A press that never travels further than Qt's drag distance is left alone,
    so a button is still an ordinary click.
    """

    def __init__(self, widget, panel, payload):
        self.widget = widget
        self.panel = panel
        self.payload = payload
        self.origin = None

    def press(self, event):
        self.origin = (event.position().toPoint()
                       if event.button() == qt.LEFT_BUTTON else None)

    def move(self, event):
        """True when a drag was started, in which case the event is used up."""
        if self.origin is None or not (event.buttons() & qt.LEFT_BUTTON):
            return False
        travelled = (event.position().toPoint() - self.origin).manhattanLength()
        if travelled < qt.QtWidgets.QApplication.startDragDistance():
            return False
        self.origin = None
        self.panel.start_drag(self.widget, self.payload)
        return True


class ShortcutButton(qt.QtWidgets.QPushButton):
    """A shortcut that can also be dragged, and dropped on to place another."""

    def __init__(self, record, panel):
        super().__init__(record["label"] or "(unnamed)")
        self.setObjectName("shortcutButton")
        self.setAcceptDrops(True)
        self.record = record
        self._panel = panel
        self._drag = _DragStarter(self, panel, ("button", record))

    def mousePressEvent(self, event):
        self._drag.press(event)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self._drag.move(event):
            super().mouseMoveEvent(event)

    def _after(self, event):
        return event.position().x() > self.width() / 2

    def dragEnterEvent(self, event):
        self._track(event)

    def dragMoveEvent(self, event):
        self._track(event)

    def _track(self, event):
        payload = self._panel.dragging()
        if payload is None:
            event.ignore()
            return
        kind, item = payload
        if kind == "button" and item is not self.record:
            self._panel.mark(self, "after" if self._after(event) else "before")
        elif kind == "group" and item != (self.record["group"] or ""):
            # A category dropped on a button goes in front of that button's
            # category, so the mark is drawn on that category's heading.
            self._panel.mark(self._panel.heading_for(self.record["group"]), "before")
        else:
            self._panel.mark(None)
            event.ignore()
            return
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._panel.mark(None)

    def dropEvent(self, event):
        self._panel.mark(None)
        payload = self._panel.dragging()
        if payload is None:
            return
        kind, item = payload
        if kind == "button" and item is not self.record:
            self._panel.queue_drop(("place", item, self.record, self._after(event)))
        elif kind == "group":
            self._panel.queue_drop(("group", item, self.record["group"] or ""))
        event.acceptProposedAction()


class GroupHeading(qt.QtWidgets.QLabel):
    """A category heading: clicked to collapse, dragged to reorder, dropped on to regroup."""

    def __init__(self, group, panel, collapsed=False):
        arrow = "\u25b8" if collapsed else "\u25be"
        super().__init__(f"{arrow} {(group or config.CUSTOM_GROUP).upper()}")
        self.setObjectName("groupLabel")
        self.setAcceptDrops(True)
        self.setCursor(qt.QtGui.QCursor(qt.QtCore.Qt.CursorShape.PointingHandCursor))
        self.setToolTip("Click to collapse or expand. Drag to reorder categories, or "
                        "drop a button here to move it in.\n"
                        "Right-click to rename, move or colour.")
        self.setContextMenuPolicy(qt.CUSTOM_CONTEXT_MENU)
        self.customContextMenuRequested.connect(
            lambda point: panel.heading_menu(group, self.mapToGlobal(point)))
        self.group = group
        self.collapsed = collapsed
        self._panel = panel
        self._drag = _DragStarter(self, panel, ("group", group))

    def mousePressEvent(self, event):
        # Accepted, or the label passes the press on and never sees the moves.
        self._drag.press(event)
        event.accept()

    def mouseMoveEvent(self, event):
        self._drag.move(event)

    def mouseReleaseEvent(self, event):
        # A drag clears the press, so only a press that stayed put is a click.
        if event.button() == qt.LEFT_BUTTON and self._drag.origin is not None:
            self._drag.origin = None
            self._panel.toggle_group(self.group)
        event.accept()

    def dragEnterEvent(self, event):
        self._track(event)

    def dragMoveEvent(self, event):
        self._track(event)

    def _track(self, event):
        payload = self._panel.dragging()
        if payload is None or (payload[0] == "group" and payload[1] == self.group):
            self._panel.mark(None)
            event.ignore()
            return
        self._panel.mark(self, "into" if payload[0] == "button" else "before")
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._panel.mark(None)

    def dropEvent(self, event):
        self._panel.mark(None)
        payload = self._panel.dragging()
        if payload is None:
            return
        kind, item = payload
        if kind == "button":
            self._panel.queue_drop(("into", item, self.group))
        elif item != self.group:
            self._panel.queue_drop(("group", item, self.group))
        event.acceptProposedAction()


class ButtonCanvas(qt.QtWidgets.QWidget):
    """The area under the buttons: a drop below the last one sends it to the end.

    Only below the last button, not in the gaps between buttons, where a drop
    sending something to the end of the bar would be a surprise.
    """

    def __init__(self, panel):
        super().__init__()
        self.setObjectName("buttonCanvas")
        self.setAcceptDrops(True)
        self._panel = panel

    def _below_everything(self, event):
        bottom = max((child.geometry().bottom() for child in
                      self.findChildren(qt.QtWidgets.QWidget,
                                        options=qt.QtCore.Qt.FindChildOption.FindDirectChildrenOnly)
                      if child.isVisible()), default=-1)
        return event.position().y() > bottom

    def dragEnterEvent(self, event):
        self._track(event)

    def dragMoveEvent(self, event):
        self._track(event)

    def _track(self, event):
        if self._panel.dragging() is None or not self._below_everything(event):
            self._panel.mark(None)
            event.ignore()
            return
        if self._panel.dragging()[0] == "button":
            self._panel.mark(self._panel.last_button(), "after")
        else:
            self._panel.mark(None)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._panel.mark(None)

    def dropEvent(self, event):
        self._panel.mark(None)
        payload = self._panel.dragging()
        if payload is None:
            return
        kind, item = payload
        self._panel.queue_drop(("end", item) if kind == "button" else ("group", item, None))
        event.acceptProposedAction()


class MoveGrip(qt.QtWidgets.QLabel):
    """The handle that moves the borderless overlay window."""

    def __init__(self):
        super().__init__("\u2261")
        self.setObjectName("moveGrip")
        self.setAlignment(qt.ALIGN_CENTER)
        self.setFixedWidth(18)
        self.setToolTip("Drag to move the bar")
        self.setCursor(qt.QtGui.QCursor(qt.QtCore.Qt.CursorShape.SizeAllCursor))

    def mousePressEvent(self, event):
        handle = self.window().windowHandle()
        if event.button() == qt.LEFT_BUTTON and handle is not None:
            # The system move keeps snapping and multi-monitor moves native.
            handle.startSystemMove()
        event.accept()


class ResizeGrip(qt.QtWidgets.QLabel):
    """Resizes the overlay from the toolbar: drag right to widen, down to lengthen.

    Kept on the top row beside the move handle, where both are found together;
    a grip in the bottom corner sits over the viewport and is easy to lose.
    """

    def __init__(self):
        super().__init__()
        self.setObjectName("resizeGrip")
        self.setToolTip("Drag to resize the bar")
        self.setCursor(qt.QtGui.QCursor(qt.QtCore.Qt.CursorShape.SizeFDiagCursor))
        self.setFixedWidth(18)
        self._start = None

    def mousePressEvent(self, event):
        if event.button() == qt.LEFT_BUTTON:
            self._start = (event.globalPosition().toPoint(), self.window().size())
        event.accept()

    def mouseMoveEvent(self, event):
        if self._start is None:
            return
        origin, size = self._start
        delta = event.globalPosition().toPoint() - origin
        window = self.window()
        smallest = window.minimumSizeHint()
        window.resize(max(smallest.width(), size.width() + delta.x()),
                      max(smallest.height(), size.height() + delta.y()))

    def mouseReleaseEvent(self, event):
        self._start = None

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = qt.QtGui.QPainter(self)
        try:
            painter.setRenderHint(qt.QtGui.QPainter.RenderHint.Antialiasing)
            colour = "#ffffff" if self.underMouse() else "#8f8f8f"
            painter.setPen(qt.QtGui.QPen(qt.QtGui.QColor(colour), 1.2))
            # The usual corner-grip lines, centred in the box.
            right = self.width() / 2 + 4
            bottom = self.height() / 2 + 4
            for step in (3, 6, 9):
                painter.drawLine(qt.QtCore.QPointF(right - step, bottom),
                                 qt.QtCore.QPointF(right, bottom - step))
        finally:
            painter.end()


# ---------------------------------------------------------------------------
# The bar
# ---------------------------------------------------------------------------

class ShortcutsPanel(qt.QtWidgets.QWidget):
    """A grid of buttons, one per saved shortcut."""

    def __init__(self, parent=None, overlay=False):
        super().__init__(parent)
        self.setObjectName("MayaShortcutsPanel")
        style.apply(self)
        self._overlay = overlay

        # In display order from the start, so moving a button one place moves
        # it one place on screen even in a file saved with a heading split up.
        self._records = config.ordered(config.load_shortcuts())

        self._drag_payload = None
        self._pending_drop = None
        self._marked = None
        self._headings = {}
        self._last_button = None

        self.status = qt.QtWidgets.QLabel("")
        self.status.setObjectName("statusLabel")
        self.status.setWordWrap(True)

        new = qt.QtWidgets.QPushButton("New")
        new.setObjectName("newButton")
        new.setToolTip("Add a Python or MEL shortcut button")
        new.clicked.connect(self.add_by_hand)

        more = qt.QtWidgets.QPushButton("...")
        more.setToolTip("Help, shelf button, backup and panel options")
        more.setMaximumWidth(28)
        more.clicked.connect(self._show_options)

        # One row, so the bar costs a single line of height before the buttons
        # start. Help and Shelf are used once and live in the options menu.
        self._toolbar_widgets = []
        toolbar = qt.QtWidgets.QHBoxLayout()
        toolbar.setSpacing(3)
        if overlay:
            # No title bar in the overlay, so the bar brings its own handle.
            grip = MoveGrip()
            toolbar.addWidget(grip)
            self._toolbar_widgets.append(grip)
        toolbar.addWidget(new, 1)
        toolbar.addWidget(more)
        self._toolbar_widgets.extend([new, more])
        if overlay:
            resize_grip = ResizeGrip()
            toolbar.addWidget(resize_grip)
            shut = qt.QtWidgets.QPushButton("\u00d7")
            shut.setToolTip("Close the bar. Reopen it the way you opened it: menu, shelf or hotkey.")
            shut.setFixedWidth(18)
            shut.setStyleSheet("padding: 0;")
            shut.clicked.connect(lambda: qt.QtCore.QTimer.singleShot(0, close))
            toolbar.addWidget(shut)
            self._toolbar_widgets.extend([resize_grip, shut])

        self.canvas = ButtonCanvas(self)
        self.canvas_layout = qt.QtWidgets.QVBoxLayout(self.canvas)
        self.canvas_layout.setContentsMargins(3, 2, 3, 4) if overlay else self.canvas_layout.setContentsMargins(0, 0, 0, 0)
        self.canvas_layout.setSpacing(4 if overlay else 3)

        scroll = qt.QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.canvas)
        scroll.setHorizontalScrollBarPolicy(qt.SCROLLBAR_OFF)

        layout = qt.QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6) if overlay else layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        layout.addLayout(toolbar)
        if overlay:
            # Under the toolbar: at the foot of a see-through window it would
            # float on its own, far below the buttons it is talking about.
            layout.addWidget(self.status)
            layout.addWidget(scroll, 1)
        else:
            layout.addWidget(scroll, 1)
            layout.addWidget(self.status)

        self._dialogs = {}
        self._apply_toolbar_shadows()
        self.rebuild()
        if overlay:
            self.restyle_overlay()

        self._tracked = None
        self._cursor_spot = None
        self._geometry_timer = qt.QtCore.QTimer(self)
        self._geometry_timer.setSingleShot(True)
        self._geometry_timer.setInterval(400)
        self._geometry_timer.timeout.connect(self.save_geometry)
        self.hider = FadeMode(self)

    def showEvent(self, event):
        super().showEvent(event)
        self._track_window()
        self.hider.shown()

    def hideEvent(self, event):
        if self._geometry_timer.isActive():
            self._geometry_timer.stop()
            self.save_geometry()
        super().hideEvent(event)
        self.hider.apply()

    # -- remembering where the bar sits ------------------------------------

    def floating_window(self):
        """The window of the bar's own, or None while docked into Maya's."""
        window = self.window()
        if window is None or window is self or not window.isWindow():
            return None
        if window.objectName() == "MayaWindow":
            return None
        return window

    def _track_window(self):
        window = self.floating_window()
        if window is self._tracked:
            return
        if qt.alive(self._tracked):
            self._tracked.removeEventFilter(self)
        self._tracked = window
        if window is not None:
            window.installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self._tracked and event.type() in (
                qt.QtCore.QEvent.Type.Move, qt.QtCore.QEvent.Type.Resize):
            self._geometry_timer.start()
        return super().eventFilter(watched, event)

    def save_geometry(self):
        """Remember where the buttons are on screen, unless docked."""
        if self.floating_window() is None:
            return
        corner = self.mapToGlobal(qt.QtCore.QPoint(0, 0))
        geometry = [corner.x(), corner.y(), self.width(), self.height()]
        saved = config.get("window_geometry") or []
        if self._cursor_spot is not None and self.window().pos() == self._cursor_spot:
            # Where the mouse happened to be is not a place the artist chose.
            if len(saved) == 4:
                geometry[:2] = saved[:2]
        else:
            self._cursor_spot = None
        config.set_value("window_geometry", geometry)

    def note_cursor_spot(self):
        """Mark where the window now sits as put there for the mouse."""
        window = self.floating_window()
        self._cursor_spot = window.pos() if window is not None else None

    def place(self, rect=None, at_cursor=False):
        """Move a floating window so the buttons land on ``rect``, or where they were last."""
        window = self.floating_window()
        rect = rect or saved_geometry()
        if window is None or rect is None:
            return
        if isinstance(window, OverlayWindow):
            # All panel, and not laid out yet if it has never been shown.
            window.setGeometry(rect)
        else:
            # The window's frame, title and tabs sit around the panel, so move
            # and size it by the panel's offset rather than setting it to rect.
            window.resize(window.width() + rect.width() - self.width(),
                          window.height() + rect.height() - self.height())
            corner = self.mapToGlobal(qt.QtCore.QPoint(0, 0))
            window.move(window.pos() + rect.topLeft() - corner)
        if at_cursor:
            self.note_cursor_spot()
        else:
            self._cursor_spot = None

    # -- overlay -----------------------------------------------------------

    @staticmethod
    def overlay_background():
        try:
            percent = int(config.get("overlay_background") or 0)
        except (TypeError, ValueError):
            percent = 0
        return max(0, min(100, percent))

    def restyle_overlay(self):
        self.setStyleSheet(style.overlay_sheet(self.overlay_background()))

    def _shadows_active(self):
        return bool(self._overlay and config.get("button_shadow"))

    @staticmethod
    def _apply_shadow(widget, enabled):
        if not qt.alive(widget):
            return
        if enabled:
            effect = qt.QtWidgets.QGraphicsDropShadowEffect(widget)
            effect.setBlurRadius(7)
            effect.setOffset(0, 2)
            effect.setColor(qt.QtGui.QColor(0, 0, 0, 150))
            widget.setGraphicsEffect(effect)
        else:
            widget.setGraphicsEffect(None)

    def _apply_toolbar_shadows(self):
        enabled = self._shadows_active()
        for widget in self._toolbar_widgets:
            self._apply_shadow(widget, enabled)

    def _set_shadow(self, enabled):
        config.set_value("button_shadow", enabled)
        self._apply_toolbar_shadows()
        self.rebuild()

    def _set_background(self, percent):
        config.set_value("overlay_background", percent)
        self.restyle_overlay()

    def _set_away(self, enabled):
        config.set_value("hide_when_away", enabled)
        self.hider.apply()

    # -- building ----------------------------------------------------------

    def rebuild(self):
        """Redraw every button from the current records."""
        _clear_layout(self.canvas_layout)
        self._marked = None
        self._headings = {}
        self._last_button = None

        show_groups = config.get("show_groups")
        columns = max(1, int(config.get("columns") or 2))
        if not self._records:
            empty = qt.QtWidgets.QLabel(
                "No shortcuts yet. Press New to add a Python or MEL button.")
            empty.setObjectName("pathLabel")
            empty.setWordWrap(True)
            empty.setAlignment(qt.ALIGN_CENTER)
            self.canvas_layout.addWidget(empty)

        collapsed = self.collapsed_groups()
        for group, records in config.groups(self._records):
            if show_groups:
                # Always draw one, falling back for the ungrouped: a button with
                # no heading would otherwise read as part of the group above it.
                heading = GroupHeading(group, self, collapsed=group in collapsed)
                self._headings[group] = heading
                if self._overlay:
                    # Hugging its text: a full-width solid strip would cover
                    # the very viewport the overlay is meant to show.
                    self.canvas_layout.addWidget(heading, 0, qt.ALIGN_LEFT)
                else:
                    self.canvas_layout.addWidget(heading)
                # Only with headings on: with them off there would be nothing
                # left to click to bring the buttons back.
                if group in collapsed:
                    continue

            grid = qt.QtWidgets.QGridLayout()
            grid.setSpacing(5 if self._shadows_active() else 3)
            for offset, record in enumerate(records):
                self._last_button = self._button(record)
                grid.addWidget(self._last_button, offset // columns, offset % columns)
            for column in range(columns):
                grid.setColumnStretch(column, 1)
            self.canvas_layout.addLayout(grid)

        self.canvas_layout.addStretch(1)
    def _button(self, record):
        button = ShortcutButton(record, self)
        button.setToolTip(f"{record['tooltip'] or _describe(record)}\n"
                          "Drag to move. Right-click to edit, colour or regroup.")
        button.clicked.connect(lambda _=False, r=record: self.fire(r))
        button.setContextMenuPolicy(qt.CUSTOM_CONTEXT_MENU)
        button.customContextMenuRequested.connect(
            lambda point, r=record, b=button: self._context_menu(r, b, point))

        if record["color"]:
            button.setStyleSheet(style.button_sheet(record["color"]))
        if self._shadows_active():
            self._apply_shadow(button, True)
        return button

    # -- rearranging -------------------------------------------------------

    def dragging(self):
        """What is being dragged, as ("button", record) or ("group", name)."""
        return self._drag_payload

    # -- collapsing --------------------------------------------------------

    @staticmethod
    def collapsed_groups():
        stored = config.get("collapsed") or []
        return {str(name) for name in stored} if isinstance(stored, list) else set()

    def _store_collapsed(self, names):
        # Only categories that still exist, so the setting does not collect
        # every name a category has ever had.
        existing = set(config.group_names(self._records))
        config.set_value("collapsed", sorted(set(names) & existing))
        # Deferred: a click on a heading asks for this, and the rebuild deletes
        # that heading while its own mouse handler is still running.
        qt.QtCore.QTimer.singleShot(0, lambda: self.rebuild() if qt.alive(self) else None)

    def toggle_group(self, group):
        names = self.collapsed_groups()
        names.symmetric_difference_update({group})
        self._store_collapsed(names)

    def collapse_all(self, collapse):
        self._store_collapsed(config.group_names(self._records) if collapse else [])

    def heading_for(self, group):
        return self._headings.get(group or "")

    def last_button(self):
        return self._last_button

    def mark(self, widget, where=None):
        """Show where a drop would land; only one place is marked at a time."""
        if qt.alive(self._marked) and self._marked is not widget:
            self._marked.setProperty("dropTarget", "")
            style.repolish(self._marked)
        self._marked = widget if where else None
        if widget is not None and qt.alive(widget) and widget.property("dropTarget") != (where or ""):
            widget.setProperty("dropTarget", where or "")
            style.repolish(widget)

    def start_drag(self, source, payload):
        self._drag_payload = payload
        self._pending_drop = None
        if isinstance(source, qt.QtWidgets.QAbstractButton):
            # Or it stays drawn pressed, and fires on the next release.
            source.setDown(False)

        mime = qt.QtCore.QMimeData()
        mime.setData(_DRAG_MIME, qt.QtCore.QByteArray(b"1"))
        drag = qt.QtGui.QDrag(source)
        drag.setMimeData(mime)
        picture = source.grab()
        drag.setPixmap(picture)
        drag.setHotSpot(qt.QtCore.QPoint(picture.width() // 2, picture.height() // 2))
        drag.exec(qt.MOVE_ACTION)

        self._drag_payload = None
        self.mark(None)
        # Applied after the drag has fully unwound: the rebuild a drop causes
        # deletes the very widget the drag started from.
        if self._pending_drop is not None:
            qt.QtCore.QTimer.singleShot(0, self._commit_drop)

    def queue_drop(self, operation):
        self._pending_drop = operation

    def _commit_drop(self):
        operation, self._pending_drop = self._pending_drop, None
        if operation is None or not qt.alive(self):
            return
        kind = operation[0]
        if kind == "place":
            _, record, target, after = operation
            self._records = config.place_record(self._records, record, target, after)
        elif kind == "into":
            _, record, group = operation
            self._records = config.move_to_group(self._records, record, group)
        elif kind == "end":
            self._records = config.move_to_end(self._records, operation[1])
        elif kind == "group":
            _, group, before = operation
            self._records = config.move_group(self._records, group, before)
        self._save()
        self.rebuild()

    def _recolor(self, record, color):
        record["color"] = config.clean_color(color)
        self._save()
        self.rebuild()

    def _regroup(self, record, group):
        self._records = config.move_to_group(self._records, record, group)
        self._save()
        self.rebuild()

    def _regroup_new(self, record):
        name, ok = qt.QtWidgets.QInputDialog.getText(
            self, "New category", "Category name:",
            qt.QtWidgets.QLineEdit.EchoMode.Normal, "")
        if ok and name.strip():
            self._regroup(record, name.strip())

    def heading_menu(self, group, global_pos):
        names = config.group_names(self._records)
        position = names.index(group) if group in names else -1
        members = [r for r in self._records if (r["group"] or "") == group]
        colors = {r["color"] for r in members}
        shared = colors.pop() if len(colors) == 1 else ""

        collapsed = self.collapsed_groups()
        menu = qt.QtWidgets.QMenu(self)
        menu.addAction("Expand" if group in collapsed else "Collapse",
                       lambda: self.toggle_group(group))
        every = menu.addAction("Collapse all", lambda: self.collapse_all(True))
        every.setEnabled(not set(names) <= collapsed)
        none = menu.addAction("Expand all", lambda: self.collapse_all(False))
        none.setEnabled(bool(set(names) & collapsed))
        menu.addSeparator()
        menu.addAction("Rename category...", lambda: self._rename_group(group))
        up = menu.addAction("Move category up", lambda: self._step_group(group, -1))
        up.setEnabled(position > 0)
        down = menu.addAction("Move category down", lambda: self._step_group(group, 1))
        down.setEnabled(0 <= position < len(names) - 1)
        menu.addSeparator()
        colour = qt.submenu(menu, "Colour all its buttons")
        fill_color_menu(colour, shared, lambda c: self._color_group(group, c))
        qt.exec_menu(menu, global_pos)

    def _rename_group(self, group):
        name, ok = qt.QtWidgets.QInputDialog.getText(
            self, "Rename category", "Category name:",
            qt.QtWidgets.QLineEdit.EchoMode.Normal, group or config.CUSTOM_GROUP)
        new = name.strip()
        if not ok or new == group:
            return
        was_collapsed = group in self.collapsed_groups()
        self._records = config.rename_group(self._records, group, new)
        self._save()
        names = self.collapsed_groups() - {group}
        if was_collapsed:
            names.add(new)
        self._store_collapsed(names)
        self.rebuild()

    def _step_group(self, group, step):
        self._records = config.step_group(self._records, group, step)
        self._save()
        self.rebuild()

    def _color_group(self, group, color):
        self._records = config.color_group(self._records, group, color)
        self._save()
        self.rebuild()

    def say(self, message):
        """Show a message under the buttons; an empty one hides the strip."""
        self.status.setText(message)
        self.status.setVisible(bool(message))

    # -- actions -----------------------------------------------------------

    def fire(self, record):
        learned_before = record.get("workspace_control")
        ok, message = commands.run(record, raise_if_open=bool(config.get("raise_if_open")))
        label = record["label"] or "Shortcut"
        self.say(f"{label}: {message}" if ok else f"{label} failed. {message}")
        # run() learns the control it opened; keep it so the next press raises
        # rather than reopening.
        if record.get("workspace_control") != learned_before:
            self._save()

    # -- dialogs -----------------------------------------------------------

    def _show_dialog(self, key, build, on_accept):
        """Open a dialog without blocking Maya.

        These used to be modal, which froze the whole session while one was
        open -- so a command could not be tried against a selection made after
        the window appeared. One of each is open at a time; asking again brings
        the existing window forward rather than stacking a second behind it.
        """
        existing = self._dialogs.get(key)
        if qt.alive(existing):
            existing.raise_()
            existing.activateWindow()
            return existing

        dialog = build()
        self._dialogs[key] = dialog
        dialog.accepted.connect(lambda: on_accept(dialog))
        dialog.finished.connect(lambda _result: self._forget_dialog(key, dialog))
        dialog.show()
        return dialog

    def _forget_dialog(self, key, dialog):
        if self._dialogs.get(key) is dialog:
            del self._dialogs[key]
        # Deferred, so whatever is still handling ``accepted`` can read it.
        dialog.deleteLater()

    def add_by_hand(self):
        return self._show_dialog(
            "new",
            lambda: EditDialog(config.blank(group=config.CUSTOM_GROUP), parent=self),
            self._created)

    def add_by_pick(self):
        dialog = self.add_by_hand()
        if qt.alive(dialog):
            dialog.start_pick()

    def _created(self, dialog):
        record = dialog.result_record()
        if not record["command"]:
            self.say("Nothing added: the command was empty.")
            return
        self._records.append(record)
        self._save()
        self.rebuild()

    def _context_menu(self, record, button, point):
        menu = qt.QtWidgets.QMenu(self)
        menu.addAction("Edit...", lambda: self._edit(record))
        menu.addAction("Duplicate", lambda: self._duplicate(record))
        menu.addSeparator()
        colour = qt.submenu(menu, "Colour")
        fill_color_menu(colour, record["color"], lambda c: self._recolor(record, c))
        regroup = qt.submenu(menu, "Move to category")
        current = record["group"] or ""
        for name in config.group_names(self._records):
            action = regroup.addAction(name or config.CUSTOM_GROUP)
            action.setCheckable(True)
            action.setChecked(name == current)
            action.triggered.connect(lambda _=False, n=name: self._regroup(record, n))
        regroup.addSeparator()
        regroup.addAction("New category...", lambda: self._regroup_new(record))
        menu.addAction("Move up", lambda: self._move(record, -1))
        menu.addAction("Move down", lambda: self._move(record, 1))
        menu.addSeparator()
        menu.addAction("Remove", lambda: self._remove(record))
        qt.exec_menu(menu, button.mapToGlobal(point))

    def _edit(self, record):
        # Keyed on the record itself, so two different buttons can be edited
        # side by side but the same one only once.
        self._show_dialog(
            ("edit", id(record)),
            lambda: EditDialog(record, parent=self),
            lambda dialog: self._edited(record, dialog))

    def _edited(self, record, dialog):
        # The bar is live while the dialog is open, so the button may have
        # been moved or removed in the meantime; look it up now, not before.
        index = self._index_of(record)
        if index is None:
            self.say("That button was removed while it was being edited.")
            return
        self._records[index] = dialog.result_record()
        self._save()
        self.rebuild()

    def _duplicate(self, record):
        index = self._index_of(record)
        if index is None:
            return
        copy = dict(record)
        copy["label"] = (record["label"] or "Shortcut") + " copy"
        self._records.insert(index + 1, copy)
        self._save()
        self.rebuild()

    def _remove(self, record):
        index = self._index_of(record)
        if index is None:
            return
        del self._records[index]
        self._save()
        self.rebuild()

    def _move(self, record, step):
        """One place along, joining the next category when it steps past an end."""
        self._records = config.step_record(self._records, record, step)
        self._save()
        self.rebuild()

    def _index_of(self, record):
        for index, candidate in enumerate(self._records):
            if candidate is record:
                return index
        return None

    def _save(self):
        # An edit can change a heading, which would otherwise leave the button
        # stored in one place and drawn in another.
        self._records = config.ordered(self._records)
        config.save_shortcuts(self._records)

    # -- options -----------------------------------------------------------

    def _show_options(self):
        menu = qt.QtWidgets.QMenu(self)

        menu.addAction("Pick tool from Maya...", self.add_by_pick)
        menu.addSeparator()
        menu.addAction("Help", self.open_help)
        menu.addAction("Add a button to the shelf", self.add_to_shelf)
        menu.addAction("Hotkeys...", self.set_hotkeys)
        menu.addSeparator()

        columns = qt.submenu(menu, "Columns")
        current = int(config.get("columns") or 2)
        for count in (1, 2, 3, 4):
            action = columns.addAction(str(count))
            action.setCheckable(True)
            action.setChecked(count == current)
            action.triggered.connect(lambda _=False, c=count: self._set("columns", c))

        headings = menu.addAction("Show headings")
        headings.setCheckable(True)
        headings.setChecked(bool(config.get("show_groups")))
        headings.triggered.connect(lambda state: self._set("show_groups", bool(state)))

        raising = menu.addAction("Raise a panel that is already open")
        raising.setCheckable(True)
        raising.setChecked(bool(config.get("raise_if_open")))
        raising.triggered.connect(lambda state: self._set("raise_if_open", bool(state)))

        menu.addSeparator()
        mode = menu.addAction("Overlay (see-through background)")
        mode.setCheckable(True)
        mode.setChecked(self._overlay)
        mode.setToolTip("The bar in its own borderless window over Maya, with only "
                        "the buttons solid. Untick to go back to a dockable panel.")
        mode.triggered.connect(
            lambda state: qt.QtCore.QTimer.singleShot(0, lambda: set_overlay(bool(state))))
        if self._overlay:
            background = qt.submenu(menu, "Overlay background")
            level = self.overlay_background()
            for percent, label in ((0, "Clear (clicks pass through)"), (25, "25%"),
                                   (50, "50%"), (75, "75%"), (100, "Solid")):
                action = background.addAction(label)
                action.setCheckable(True)
                action.setChecked(percent == level)
                action.triggered.connect(lambda _=False, p=percent: self._set_background(p))
            shadows = menu.addAction("Button drop shadows")
            shadows.setCheckable(True)
            shadows.setChecked(bool(config.get("button_shadow")))
            shadows.setToolTip("Show a subtle drop shadow under buttons in overlay mode.")
            shadows.triggered.connect(lambda state: self._set_shadow(bool(state)))

        away = menu.addAction("Fade mode")
        away.setCheckable(True)
        away.setChecked(FadeMode.enabled())
        away.setToolTip("On: the bar fades out when the cursor moves outside it and comes "
                        "back when the cursor returns. Floating or overlay only: a docked "
                        "panel stays.")
        away.triggered.connect(lambda state: self._set_away(bool(state)))

        at_cursor = menu.addAction("Open at cursor")
        at_cursor.setCheckable(True)
        at_cursor.setChecked(bool(config.get("open_at_cursor")))
        at_cursor.setToolTip("On: the bar opens centred on the mouse. Off: it opens where you "
                             "last put it. Floating or overlay only.")
        at_cursor.triggered.connect(
            lambda state: config.set_value("open_at_cursor", bool(state)))

        menu.addSeparator()
        menu.addAction("Export preset...", self._export)
        menu.addAction("Import preset...", self._import)
        menu.addAction("Open my settings folder", self._open_data_dir)

        menu.addSeparator()
        menu.addAction("Reload from disk", self._reload)
        menu.addAction("Clear all shortcuts", self._reset)

        qt.exec_menu(menu, qt.QtGui.QCursor.pos())

    def _set(self, key, value):
        config.set_value(key, value)
        self.rebuild()

    def open_help(self):
        from . import help as open_help_page
        if open_help_page() is None:
            self.say("The help file is not next to the tool on disk. Sync the tool folder.")

    def add_to_shelf(self):
        from . import shelf
        self.say(shelf.add_to_shelf()[1])

    def set_hotkeys(self):
        from . import hotkeys
        self.say(hotkeys.open_editor()[1])

    def _reload(self):
        self._records = config.ordered(config.load_shortcuts())
        self.rebuild()

    def _reset(self):
        confirm = qt.QtWidgets.QMessageBox.question(
            self, "Clear shortcuts",
            "Remove every button from the current preset?")
        if confirm == qt.BUTTON_YES:
            self._records = config.reset_shortcuts()
            self.rebuild()

    # -- backup and transfer -----------------------------------------------

    def _export(self):
        """Write the bar to a file the artist chooses."""
        stamp = datetime.now().strftime("%Y%m%d")
        suggested = config.DATA_DIR / f"MayaShortcuts-{stamp}.json"
        path, _ = qt.QtWidgets.QFileDialog.getSaveFileName(
            self, "Export preset", str(suggested), "JSON files (*.json)")
        if not path:
            return
        try:
            written = config.write_bundle(path)
        except OSError as error:
            self.say(f"Could not write there: {error}")
            return
        self.say(f"Exported {len(self._records)} buttons to {written.name}.")

    def _import(self):
        """Replace or extend the bar from a file the artist chooses."""
        path, _ = qt.QtWidgets.QFileDialog.getOpenFileName(
            self, "Import preset", str(config.DATA_DIR),
            "JSON files (*.json)")
        if not path:
            return

        try:
            bundle = config.read_bundle(path)
        except ValueError as error:
            self.say(str(error))
            return

        incoming = len(bundle["shortcuts"])
        box = qt.QtWidgets.QMessageBox(self)
        box.setWindowTitle("Import preset")
        box.setText(f"{incoming} buttons in that file.")
        box.setInformativeText(
            "Replace swaps your current preset for this one. Add keeps what you "
            "have and appends anything new. Either way your current preset is "
            "backed up first.")
        replace = box.addButton("Replace", qt.MESSAGE_ACCEPT_ROLE)
        append = box.addButton("Add to mine", qt.MESSAGE_ACTION_ROLE)
        box.addButton(qt.MESSAGE_CANCEL)
        box.exec()

        clicked = box.clickedButton()
        if clicked not in (replace, append):
            return

        added, backup = config.import_bundle(bundle, replace=clicked is replace)
        self._records = config.ordered(config.load_shortcuts())
        self.rebuild()
        verb = "Replaced with" if clicked is replace else "Added"
        self.say(f"{verb} {added} buttons. Previous preset saved as {backup.name}.")

    def _open_data_dir(self):
        """Show the folder holding the bar, for copying it off this machine."""
        config.ensure_dirs()
        url = qt.QtCore.QUrl.fromLocalFile(str(config.DATA_DIR))
        qt.QtGui.QDesktopServices.openUrl(url)
        self.say(f"Settings folder: {config.DATA_DIR}")


def _describe(record):
    """Tooltip for a button with nothing written by hand."""
    return record["command"]


def _clear_layout(layout):
    """Empty a layout, including the grids nested inside it."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
            continue
        child = item.layout()
        if child is not None:
            _clear_layout(child)
            child.deleteLater()


# ---------------------------------------------------------------------------
# workspaceControl plumbing
# ---------------------------------------------------------------------------

def build():
    """Called by the workspaceControl uiScript to populate the panel."""
    global _PANEL
    pointer = omui.MQtUtil.findControl(CONTROL_NAME)
    if not pointer:
        return None
    host = qt.wrapInstance(int(pointer), qt.QtWidgets.QWidget)
    _PANEL = ShortcutsPanel(parent=host)
    layout = host.layout()
    if layout is None:
        layout = qt.QtWidgets.QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(_PANEL)
    return _PANEL


def ui_script():
    """What Maya runs to refill the panel, including when it restores one.

    Kept to a single line because that is what ``-uiScript`` is evaluated as.
    It puts the tools folder back on ``sys.path`` before importing, since Maya
    restores a saved workspaceControl at startup, long before anyone has
    launched the tool from a menu and put that folder there.
    """
    root = str(config.PACKAGE_ROOT).replace("\\", "/")
    return (f"import sys; sys.path.append('{root}') "
            f"if '{root}' not in sys.path else None; "
            "import MayaShortcuts.ui as maya_ui; maya_ui.build()")


# ---------------------------------------------------------------------------
# Fade mode
# ---------------------------------------------------------------------------

def _mouse_down():
    """True while any mouse button is held, anywhere on the desktop.

    Asked of Windows directly: a click in Maya's viewport or in another
    application never reaches Qt as an event the bar could see.
    """
    if sys.platform == "win32":
        state = ctypes.windll.user32.GetAsyncKeyState
        return any(state(key) & 0x8000 for key in (0x01, 0x02, 0x04))
    return qt.QtGui.QGuiApplication.mouseButtons() != qt.QtCore.Qt.MouseButton.NoButton


class FadeMode(qt.QtCore.QObject):
    """Fades a floating bar out when the cursor leaves it and back in on hover.

    A faded window stays open at zero opacity (which on Windows lets clicks
    pass through to Maya underneath) so moving the cursor back over its area
    brings it straight back. A docked panel is part of Maya's own window, which
    must never fade, so it simply stays.
    """

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self._timer = qt.QtCore.QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._check)
        self._fade = qt.QtCore.QPropertyAnimation(self)
        self._fade.setPropertyName(b"windowOpacity")
        self._fade.setDuration(40)
        self._window = None
        self._faded = False
        self._grace_until = 0.0
        self.apply()

    @staticmethod
    def enabled():
        return bool(config.get("hide_when_away"))

    def faded(self):
        return self._faded

    def apply(self):
        """Start or stop watching to match the setting and the panel."""
        if not self.enabled():
            self._timer.stop()
            self._restore()
        elif self.panel.isVisible():
            self._timer.start()
        else:
            self._timer.stop()

    def shown(self):
        self._restore()
        self._grace_until = time.monotonic() + 0.8
        self.apply()

    def reveal(self):
        """Back at full strength and in front, after fading out."""
        window = self._window
        self._restore()
        self._grace_until = time.monotonic() + 0.8
        if qt.alive(window):
            if not window.isVisible():
                window.show()
            window.raise_()
        self.apply()

    def _restore(self):
        self._fade.stop()
        self._faded = False
        self._grace_until = 0.0
        if qt.alive(self._window):
            self._window.setWindowOpacity(1.0)

    def _busy(self, pos=None):
        """True while something of the bar's own is in use away from it."""
        if self.panel.dragging() is not None:
            return True
        app = qt.QtWidgets.QApplication
        # Our menus and dialogs are separate windows; using them should not
        # fade the bar underneath.
        for widget in (app.activePopupWidget(), app.activeModalWidget()):
            if widget is not None and self._owns(widget):
                return True
        for dialog in self.panel._dialogs.values():
            if qt.alive(dialog) and dialog.isVisible():
                return True
        if pos is not None and self._owns(app.widgetAt(pos)):
            return True
        return False

    def _owns(self, widget):
        while widget is not None:
            if widget is self._window:
                return True
            widget = widget.parentWidget()
        return False

    def _check(self):
        window = self.panel.floating_window()
        if window is not self._window:
            # Docked, undocked or re-hosted since the last look.
            self._restore()
            self._window = window
            self._fade.setTargetObject(window)
        if window is None:
            return

        pos = qt.QtGui.QCursor.pos()
        inside = window.frameGeometry().contains(pos) or self._busy(pos)
        down = _mouse_down()

        if self._faded:
            # Ignore a drag sweeping across from Maya while a mouse button is held.
            if inside and not down:
                self._grace_until = 0.0
                self._fade_in()
            return

        if inside:
            self._grace_until = 0.0
            return

        if down or time.monotonic() < self._grace_until:
            return

        self._fade_out()

    def _fade_to(self, opacity):
        self._fade.stop()
        self._fade.setStartValue(self._window.windowOpacity())
        self._fade.setEndValue(opacity)
        self._fade.start()

    def _fade_out(self):
        self._faded = True
        self._fade_to(0.0)

    def _fade_in(self):
        self._faded = False
        self._fade_to(1.0)


# ---------------------------------------------------------------------------
# The overlay window
# ---------------------------------------------------------------------------

class OverlayWindow(qt.QtWidgets.QWidget):
    """The bar in a borderless window whose background can be see-through.

    A Maya workspaceControl cannot do this: its floating window is Maya's,
    framed, and painted solid, and fading the whole window fades the buttons
    with it. This is a tool window of Maya's main window instead, so it stays
    above Maya without covering other applications, and goes when Maya does.
    """

    def __init__(self, parent=None):
        flags = qt.QtCore.Qt.WindowType.Tool | qt.QtCore.Qt.WindowType.FramelessWindowHint
        super().__init__(parent, flags)
        self.setObjectName(OVERLAY_NAME)
        self.setWindowTitle(CONTROL_LABEL)
        self.setAttribute(qt.QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)

        self.panel = ShortcutsPanel(parent=self, overlay=True)
        layout = qt.QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.panel, 1)
        self._place()

    def _place(self):
        # The window is all panel, so the buttons' rectangle is its geometry.
        rect = saved_geometry()
        if rect is not None:
            self.setGeometry(rect)
            return
        self.resize(310, 340)
        anchor = self.parentWidget() or qt.QtGui.QGuiApplication.primaryScreen()
        centre = anchor.geometry().center()
        self.move(centre - self.rect().center())


def saved_geometry():
    """Where the buttons were last on screen, or None to let the window choose."""
    saved = config.get("window_geometry") or []
    if len(saved) != 4:
        return None
    try:
        rect = qt.QtCore.QRect(*(int(v) for v in saved))
    except (TypeError, ValueError):
        return None
    # A monitor unplugged since would otherwise leave it off-screen.
    if qt.QtGui.QGuiApplication.screenAt(rect.center()) is None:
        return None
    return rect


def cursor_geometry(size, point=None):
    """A rectangle of ``size`` centred on ``point`` (the mouse), kept on its screen."""
    point = point or qt.QtGui.QCursor.pos()
    screen = (qt.QtGui.QGuiApplication.screenAt(point)
              or qt.QtGui.QGuiApplication.primaryScreen())
    area = screen.availableGeometry()
    rect = qt.QtCore.QRect(qt.QtCore.QPoint(0, 0), size)
    rect.moveCenter(point)
    rect.moveLeft(max(area.left(), min(rect.left(), area.right() + 1 - rect.width())))
    rect.moveTop(max(area.top(), min(rect.top(), area.bottom() + 1 - rect.height())))
    return rect


def _maya_window():
    pointer = omui.MQtUtil.mainWindow()
    return qt.wrapInstance(int(pointer), qt.QtWidgets.QWidget) if pointer else None


def _show_overlay():
    global _PANEL, _OVERLAY
    if not qt.alive(_OVERLAY):
        _OVERLAY = OverlayWindow(parent=_maya_window())
    _PANEL = _OVERLAY.panel
    if not _OVERLAY.isVisible():
        if config.get("open_at_cursor"):
            _OVERLAY.setGeometry(cursor_geometry(_OVERLAY.size()))
            _PANEL.note_cursor_spot()
        else:
            _OVERLAY.panel.place()
    _OVERLAY.show()
    _OVERLAY.raise_()
    return OVERLAY_NAME


def _close_overlay():
    global _OVERLAY
    if qt.alive(_OVERLAY):
        _OVERLAY.close()
        _OVERLAY.deleteLater()
    _OVERLAY = None


def set_overlay(enabled):
    """Switch between the dockable panel and the see-through overlay."""
    current = panel()
    if current is not None and current.isVisible():
        current.save_geometry()
    config.set_value("overlay", bool(enabled))
    close()
    show()


def toggle():
    """Show the bar, or hide it if it is showing. For a hotkey."""
    current = panel()
    if current is not None and current.hider.faded():
        return show()
    if config.get("overlay"):
        if qt.alive(_OVERLAY) and _OVERLAY.isVisible():
            _OVERLAY.hide()
            return None
        return show()
    exists = cmds.workspaceControl(CONTROL_NAME, query=True, exists=True)
    if exists and cmds.workspaceControl(CONTROL_NAME, query=True, visible=True):
        cmds.workspaceControl(CONTROL_NAME, edit=True, visible=False)
        return None
    return show()


def toggle_overlay():
    """Switch between the overlay and the dockable panel. For a hotkey."""
    set_overlay(not config.get("overlay"))


def _register_hotkeys():
    # Every time, so the commands follow the tool if it moves to a new share.
    try:
        from . import hotkeys
        hotkeys.register()
    except Exception:
        pass


def show():
    """Create or raise the shortcut bar, in whichever mode was last chosen."""
    config.ensure_dirs()
    _register_hotkeys()
    current = panel()
    if current is not None and current.hider.faded():
        # Coming back from a fade counts as opening, so it is placed the same way.
        if config.get("open_at_cursor") and current.floating_window() is not None:
            current.place(cursor_geometry(current.size()), at_cursor=True)
        else:
            current.place()
        current.hider.reveal()
    if config.get("overlay"):
        return _show_overlay()
    at = qt.QtGui.QCursor.pos() if config.get("open_at_cursor") else None
    if cmds.workspaceControl(CONTROL_NAME, query=True, exists=True):
        visible = cmds.workspaceControl(CONTROL_NAME, query=True, visible=True)
        cmds.workspaceControl(CONTROL_NAME, edit=True, visible=True, restore=True)
        if not visible:
            qt.QtCore.QTimer.singleShot(0, lambda: _place_panel(at))
        return CONTROL_NAME
    rect = saved_geometry()
    cmds.workspaceControl(
        CONTROL_NAME,
        label=CONTROL_LABEL,
        retain=False,
        floating=True,
        initialWidth=rect.width() if rect else 260,
        initialHeight=rect.height() if rect else 340,
        uiScript=ui_script(),
    )
    # Maya shows and positions a new floating window after this returns, so
    # move it once that has happened, and again in case it was still settling.
    for delay in (0, 250):
        qt.QtCore.QTimer.singleShot(delay, lambda: _place_panel(at))
    return CONTROL_NAME


def _place_panel(at=None):
    """Put a floating panel where it was last, or centred on ``at`` if given."""
    current = panel()
    if current is None:
        return
    if at is None:
        current.place()
    else:
        current.place(cursor_geometry(current.size(), at), at_cursor=True)


def close():
    _close_overlay()
    if cmds.workspaceControl(CONTROL_NAME, query=True, exists=True):
        cmds.deleteUI(CONTROL_NAME)


def panel():
    return _PANEL if qt.alive(_PANEL) else None
