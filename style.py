"""Look and feel.

Styled with Maya's native dark-gray palette (``#444444`` panel background,
``#5d5d5d`` buttons, ``#2b2b2b`` inputs/menus, and ``#5285a6`` Maya blue
highlights) so the bar blends seamlessly when docked into a Maya workspace.
"""

from __future__ import annotations

from . import qtcompat as qt

PRIMARY = "#5285a6"

#: Offered first when colouring a button. Dark and muted on purpose, so white
#: labels stay readable and a coloured bar still sits with Maya's panels;
#: anything else is a click away under Custom.
BUTTON_COLORS = (
    ("Green", "#24493e"),
    ("Teal", "#1f5c63"),
    ("Blue", "#2b4a75"),
    ("Purple", "#523a73"),
    ("Red", "#7a2a27"),
    ("Orange", "#8a521c"),
    ("Olive", "#5e5a1e"),
    ("Slate", "#4a525c"),
)

#: Where something being dragged will land. Light, so it reads against any
#: button colour an artist has chosen.
DROP_MARK = "#ffffff"

STYLESHEET = """
QWidget#MayaShortcutsPanel {
    background-color: #444444;
}
/* Painted rather than left transparent so the scroll viewport always matches
   the panel background in both docked and floating windows. */
QScrollArea {
    background-color: #444444;
    border: none;
}
QScrollArea > QWidget#qt_scrollarea_viewport {
    background-color: #444444;
}
QWidget#buttonCanvas {
    background-color: #444444;
}
QLabel {
    color: #eeeeee;
    background: transparent;
}
QLabel:disabled {
    color: #7a7a7a;
}
QLabel#titleLabel {
    font-size: 16px;
    font-weight: bold;
    color: #eeeeee;
}
QLabel#subtitleLabel {
    font-size: 11px;
    color: #b8b8b8;
}
QLabel#pathLabel {
    font-size: 10px;
    color: #aaaaaa;
}
QLabel#groupLabel {
    font-size: 10px;
    font-weight: bold;
    color: #b8b8b8;
    padding: 1px 0 0 1px;
}
QLabel#statusLabel {
    font-size: 10px;
    color: #eeeeee;
    padding: 2px 6px;
    background-color: #373737;
    border: 1px solid #2e2e2e;
    border-radius: 3px;
}
QFrame#headerFrame {
    background-color: #3b3b3b;
    border: 1px solid #2e2e2e;
    border-radius: 6px;
}
QPushButton {
    background-color: #5d5d5d;
    color: #eeeeee;
    border: 1px solid #333333;
    border-radius: 4px;
    padding: 3px 8px;
}
QPushButton:hover {
    background-color: #6a6a6a;
    border-color: #5285a6;
}
QPushButton:pressed {
    background-color: #484848;
}
QPushButton:disabled {
    background-color: #4c4c4c;
    color: #8a8a8a;
}

QPushButton#newButton {
    background-color: #2f2f2f;
    color: #ffffff;
    font-weight: bold;
    border: 1px solid #222222;
}
QPushButton#newButton:hover {
    background-color: #3a3a3a;
    border-color: #5285a6;
}
QPushButton#newButton:pressed {
    background-color: #252525;
}

QPushButton#shortcutButton {
    background-color: #5d5d5d;
    color: #eeeeee;
    border: 1px solid #333333;
    border-radius: 4px;
    padding: 3px 6px;
    text-align: center;
}
QPushButton#shortcutButton:hover {
    background-color: #6a6a6a;
    border-color: #5285a6;
}
QPushButton#shortcutButton:pressed {
    background-color: #484848;
}
QPushButton#shortcutButton[dropTarget="before"] {
    border-left: 3px solid #ffffff;
}
QPushButton#shortcutButton[dropTarget="after"] {
    border-right: 3px solid #ffffff;
}
QLabel#groupLabel[dropTarget="before"] {
    border-top: 2px solid #ffffff;
}
QLabel#groupLabel[dropTarget="into"] {
    background-color: #5285a6;
    color: #ffffff;
}

QComboBox {
    background-color: #2b2b2b;
    color: #eeeeee;
    border: 1px solid #555555;
    border-radius: 4px;
    padding: 5px 8px;
}
QComboBox:hover {
    border-color: #5285a6;
}
QComboBox QAbstractItemView {
    background-color: #2b2b2b;
    color: #eeeeee;
    border: 1px solid #555555;
    selection-background-color: #5285a6;
    outline: none;
}
QGroupBox {
    background-color: #3b3b3b;
    color: #d8d8d8;
    font-weight: bold;
    border: 1px solid #2e2e2e;
    border-radius: 6px;
    margin-top: 10px;
    padding: 10px 8px 8px 8px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
    color: #d8d8d8;
}
QLineEdit, QPlainTextEdit {
    background-color: #2b2b2b;
    color: #eeeeee;
    border: 1px solid #555555;
    border-radius: 4px;
    padding: 4px;
}
QLineEdit:focus, QPlainTextEdit:focus {
    border-color: #5285a6;
}
QMenu {
    background-color: #444444;
    color: #eeeeee;
    border: 1px solid #2b2b2b;
    padding: 2px 0;
    font-size: 11px;
}
QMenu::item {
    padding: 2px 18px 2px 22px;
}
QMenu::item:selected {
    background-color: #5285a6;
    color: #ffffff;
}
QMenu::indicator {
    width: 12px;
    height: 12px;
    left: 5px;
}
QMenu::separator {
    height: 1px;
    background: #5a5a5a;
    margin: 2px 6px;
}
QToolTip {
    background-color: #373737;
    color: #eeeeee;
    border: 1px solid #262626;
    padding: 4px;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background: transparent;
    width: 8px;
    height: 8px;
    margin: 0;
}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #5a5a5a;
    border-radius: 4px;
    min-height: 20px;
    min-width: 20px;
}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {
    background: #5285a6;
}
QScrollBar::add-line, QScrollBar::sub-line {
    height: 0;
    width: 0;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
}
"""


def stylesheet() -> str:
    return STYLESHEET


def _text_for(color) -> str:
    """Black or white, whichever reads on ``color``."""
    # Rec. 709 luma: green counts most, blue least, as the eye weighs them.
    luma = 0.2126 * color.redF() + 0.7152 * color.greenF() + 0.0722 * color.blueF()
    return "#000000" if luma > 0.55 else "#ffffff"


def button_sheet(color: str) -> str:
    """A shortcut button's own stylesheet for a custom colour, or "" for none.

    Only colours are set here; padding and radius still come from the panel's
    sheet. The drop-target rules are repeated because a widget's own sheet wins
    over its parent's, and without them a coloured button would lose its drag
    marker.
    """
    if not color:
        return ""
    base = qt.QtGui.QColor(color)
    if not base.isValid():
        return ""
    hover = base.lighter(125).name()
    pressed = base.darker(125).name()
    border = base.darker(140).name()
    return f"""
QPushButton#shortcutButton {{
    background-color: {base.name()};
    color: {_text_for(base)};
    border: 1px solid {border};
}}
QPushButton#shortcutButton:hover {{
    background-color: {hover};
    border-color: #ffffff;
}}
QPushButton#shortcutButton:pressed {{
    background-color: {pressed};
}}
QPushButton#shortcutButton[dropTarget="before"] {{
    border-left: 3px solid {DROP_MARK};
}}
QPushButton#shortcutButton[dropTarget="after"] {{
    border-right: 3px solid {DROP_MARK};
}}
"""


def swatch(color: str, size: int = 14):
    """A small filled square for menus, or an empty frame for "no colour"."""
    pixmap = qt.QtGui.QPixmap(size, size)
    pixmap.fill(qt.QtGui.QColor(0, 0, 0, 0))
    painter = qt.QtGui.QPainter(pixmap)
    try:
        painter.setPen(qt.QtGui.QColor("#8a8a8a"))
        if color:
            painter.setBrush(qt.QtGui.QColor(color))
        painter.drawRect(0, 0, size - 1, size - 1)
    finally:
        painter.end()
    return qt.QtGui.QIcon(pixmap)


def repolish(widget) -> None:
    """Re-apply the stylesheet after a dynamic property used in it changed."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def build_header(title: str, subtitle: str):
    """The header block for the dialogs: tool name and one line of purpose."""
    frame = qt.QtWidgets.QFrame()
    frame.setObjectName("headerFrame")
    layout = qt.QtWidgets.QVBoxLayout(frame)
    layout.setContentsMargins(12, 8, 12, 8)
    layout.setSpacing(4)

    title_label = qt.QtWidgets.QLabel(title)
    title_label.setObjectName("titleLabel")
    title_label.setAlignment(qt.ALIGN_CENTER)
    layout.addWidget(title_label)

    subtitle_label = qt.QtWidgets.QLabel(subtitle)
    subtitle_label.setObjectName("subtitleLabel")
    subtitle_label.setAlignment(qt.ALIGN_CENTER)
    subtitle_label.setWordWrap(True)
    layout.addWidget(subtitle_label)
    return frame


def apply(widget) -> None:
    """Dress a widget and its children in the toolset palette."""
    widget.setStyleSheet(stylesheet())


def overlay_sheet(background: int) -> str:
    """Panel rules for the overlay window, on top of the normal stylesheet.

    ``background`` is the percent of the usual background left showing. At 0
    the background is not painted at all, which on Windows also lets clicks in
    the gaps between buttons fall through to Maya underneath; any alpha above
    zero catches them. Buttons, headings and the status line stay solid, or
    they would be unreadable over a busy viewport.
    """
    alpha = round(255 * max(0, min(100, background)) / 100)
    fill = f"rgba(68, 68, 68, {alpha})"
    return stylesheet() + f"""
QWidget#MayaShortcutsPanel,
QScrollArea,
QScrollArea > QWidget#qt_scrollarea_viewport,
QWidget#buttonCanvas {{
    background-color: {fill};
}}
QLabel#groupLabel {{
    background-color: #444444;
    border-radius: 3px;
    padding: 1px 5px;
}}
QLabel#moveGrip, QLabel#resizeGrip {{
    background-color: #373737;
    color: #aaaaaa;
    border: 1px solid #2e2e2e;
    border-radius: 4px;
    padding: 0;
    font-size: 13px;
}}
QLabel#moveGrip:hover, QLabel#resizeGrip:hover {{
    color: #ffffff;
    border-color: #5285a6;
}}
"""
