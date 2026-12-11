"""Таблица стилей Qt (QSS). Цвета подставляются из tokens, без жёстко записанных значений."""
from __future__ import annotations

from string import Template

from . import tokens

_QSS = Template("""
QToolTip { background: $RAISED; color: $TEXT; border: 1px solid $BORDER_STRONG; padding: 4px 6px; }

/* --- меню ------------------------------------------------------------------ */
QMenuBar { background: $BG; color: $TEXT; border-bottom: 1px solid $BORDER; padding: 2px 4px; }
QMenuBar::item { background: transparent; padding: 5px 10px; border-radius: 4px; }
QMenuBar::item:selected { background: $HOVER; }
QMenu { background: $RAISED; color: $TEXT; border: 1px solid $BORDER_STRONG; padding: 4px; }
QMenu::item { padding: 6px 28px 6px 12px; border-radius: 4px; }
QMenu::item:selected { background: $PRESSED; color: $ACCENT; }
QMenu::item:disabled { color: $TEXT3; }
QMenu::separator { height: 1px; background: $BORDER; margin: 4px 8px; }

/* --- кнопки ----------------------------------------------------------------- */
QPushButton { background: transparent; color: $TEXT; border: 1px solid $BORDER_STRONG;
              border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { background: $HOVER; border-color: $TEXT3; }
QPushButton:pressed { background: $PRESSED; }
QPushButton:disabled { color: $TEXT3; border-color: $BORDER; background: transparent; }

QPushButton#primary { background: $ACCENT; color: $ON_ACCENT; border: 1px solid $ACCENT; font-weight: 600; }
QPushButton#primary:hover { background: $ACCENT_HOVER; border-color: $ACCENT_HOVER; }
QPushButton#primary:pressed { background: $TEXT2; border-color: $TEXT2; }
QPushButton#primary:disabled { background: $PRESSED; color: $TEXT3; border-color: $PRESSED; }

QPushButton#moduleButton { background: $SURFACE; border: 1px solid $BORDER; border-radius: 10px;
                           padding: 0 26px; text-align: left; font-size: 15px; }
QPushButton#moduleButton:hover { background: $RAISED; border-color: $TEXT3; }
QPushButton#moduleButton:pressed { background: $PRESSED; }
QPushButton#moduleButton[blocked="true"] { color: $TEXT3; }

/* --- подписи ---------------------------------------------------------------- */
QLabel#appTitle { color: $ACCENT; font-size: 58px; font-weight: 700; }
QLabel#appSubtitle { color: $TEXT2; font-size: 16px; }
QLabel#secondary { color: $TEXT2; }
QLabel#projectName { color: $TEXT; font-weight: 600; }
QLabel#hint { color: $TEXT2; font-size: 12px; }
QFrame#sectionBox { background: $SURFACE; border: 1px solid $BORDER; border-radius: 8px; }
QFrame#sectionBox QLabel { background: transparent; }
QPushButton#danger:hover { background: $ERR_BG; border-color: $ERR; color: $ERR; }
QPushButton#danger:pressed { background: $ERR_BG; border-color: $ERR; color: $ERR; }

/* --- верхняя панель навигации ----------------------------------------------- */
QWidget#navBar { background: $BG; border-bottom: 1px solid $BORDER; }
QPushButton#navButton { border: 1px solid transparent; color: $TEXT2; padding: 6px 12px; }
QPushButton#navButton:hover { background: $HOVER; color: $TEXT; border-color: transparent; }
QPushButton#navButton:checked { background: $RAISED; color: $ACCENT; border-color: $BORDER; }
QPushButton#navButton:disabled { color: $TEXT3; }
QPushButton::menu-indicator { image: none; width: 0px; }

QLabel#infoBar { background: $SURFACE; border: 1px solid $BORDER; border-radius: 8px; padding: 6px 14px; }

/* --- вкладка «Анализ» ------------------------------------------------------- */
QProgressBar { background: $ALT; border: 1px solid $BORDER; border-radius: 5px; color: $TEXT;
               text-align: center; min-height: 16px; max-height: 16px; }
QProgressBar::chunk { background: $TEXT3; border-radius: 4px; }
QProgressBar[state="bad"]::chunk { background: $ERR; }

/* --- поля ввода ------------------------------------------------------------- */
QLineEdit, QPlainTextEdit, QTextEdit { background: $BASE; color: $TEXT; border: 1px solid $BORDER;
        border-radius: 6px; padding: 5px 8px; selection-background-color: $PRESSED; selection-color: $ACCENT; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus { border-color: $TEXT2; }
QLineEdit:disabled { color: $TEXT3; }

QComboBox { background: $BASE; color: $TEXT; border: 1px solid $BORDER; border-radius: 6px;
            padding: 4px 8px; min-height: 20px; }
QComboBox:hover { border-color: $TEXT3; }
QComboBox:focus { border-color: $TEXT2; }
QComboBox:disabled { color: $TEXT3; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url($ARROW); width: 10px; height: 10px; }
QComboBox QAbstractItemView { background: $RAISED; color: $TEXT; border: 1px solid $BORDER_STRONG;
        selection-background-color: $PRESSED; selection-color: $ACCENT; outline: 0; }

/* --- таблицы и списки ------------------------------------------------------- */
QTableView, QListWidget { background: $BASE; alternate-background-color: $ALT; color: $TEXT;
        border: 1px solid $BORDER; border-radius: 6px; gridline-color: $BORDER;
        selection-background-color: $PRESSED; selection-color: $ACCENT; outline: 0; }
QTableView { font-family: "Cascadia Mono", "Consolas", "Courier New", monospace; }
QTableView::item { padding: 2px 6px; }
QListWidget::item { padding: 3px 4px; }
QHeaderView::section { background: $SURFACE; color: $TEXT2; border: none; border-right: 1px solid $BORDER;
        border-bottom: 1px solid $BORDER; padding: 6px 8px; font-weight: 600; }
QTableCornerButton::section { background: $SURFACE; border: none; border-right: 1px solid $BORDER;
        border-bottom: 1px solid $BORDER; }

/* --- вкладки ---------------------------------------------------------------- */
QTabWidget::pane { border: none; border-top: 1px solid $BORDER; }
QTabBar::tab { background: transparent; color: $TEXT2; padding: 8px 16px; border: none;
               border-bottom: 2px solid transparent; margin-right: 2px; }
QTabBar::tab:hover { color: $TEXT; }
QTabBar::tab:selected { color: $ACCENT; border-bottom: 2px solid $ACCENT; }

/* --- блоки и панели --------------------------------------------------------- */
QGroupBox { border: 1px solid $BORDER; border-radius: 8px; margin-top: 16px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: $TEXT2; }
QGroupBox#graphBox { background: $SURFACE; border-color: $BORDER_STRONG; }

QDockWidget { color: $TEXT2; }
QDockWidget::title { background: $SURFACE; padding: 6px 10px; border-bottom: 1px solid $BORDER; text-align: left; }
QMainWindow::separator { background: $BORDER; width: 1px; height: 1px; }

QStatusBar { background: $BG; color: $TEXT2; border-top: 1px solid $BORDER; }
QStatusBar::item { border: none; }

/* --- полосы прокрутки ------------------------------------------------------- */
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $BORDER_STRONG; border-radius: 5px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $TEXT3; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background: $BORDER_STRONG; border-radius: 5px; min-width: 28px; }
QScrollBar::handle:horizontal:hover { background: $TEXT3; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; height: 0; background: none; border: none; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }
""")


def color_map() -> dict[str, str]:
    return {name: value for name, value in vars(tokens).items() if name.isupper()}


def chevron_svg() -> str:
    """Стрелка выпадающих списков (QSS не умеет рисовать её сам, ему нужна картинка)."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 10 10">'
            f'<path d="M1.5 3.5 L5 7 L8.5 3.5" fill="none" stroke="{tokens.TEXT2}" '
            'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def build_qss(arrow_path: str) -> str:
    """Готовая таблица стилей; arrow_path — путь к файлу стрелки (с прямыми слэшами)."""
    values = color_map()
    values["ARROW"] = arrow_path
    return _QSS.substitute(values)
