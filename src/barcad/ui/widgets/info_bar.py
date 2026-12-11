"""Инфо-строка вверху страниц процессора и постпроцессора: «Проект  имя  │  сообщение»."""
from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from ..theme import tokens as T


def info_label() -> QLabel:
    label = QLabel()
    label.setObjectName("infoBar")
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setWordWrap(True)
    label.setMinimumHeight(40)
    return label


def info_html(name: str, message: str, ok: bool | None = None) -> str:
    """Сообщение серое; жёлтое только если раздел недоступен (ok=False)."""
    color = T.WARN if ok is False else T.TEXT2
    dot = ""
    sep = f'<span style="color:{T.TEXT3}">│</span>'
    return (f'<span style="color:{T.TEXT2}">Проект</span>&nbsp;&nbsp;'
            f'<span style="color:{T.TEXT}; font-weight:600">{html.escape(name)}</span>'
            f'&nbsp;&nbsp;{sep}&nbsp;&nbsp;{dot}<span style="color:{color}">{html.escape(message)}</span>')
