"""Диалоги с кнопками на русском языке (стандартные Yes/No/Save в Qt остаются английскими)."""
from __future__ import annotations

from PySide6.QtWidgets import QMessageBox


def ask_choice(parent, title: str, text: str, labels: list[str], default: int = 0) -> int:
    """Показывает вопрос с кнопками labels. Возвращает индекс нажатой кнопки.
    Последняя кнопка считается «Отмена»: она же срабатывает на Esc и закрытие окна."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(text)
    buttons = []
    for i, label in enumerate(labels):
        role = (QMessageBox.ButtonRole.RejectRole if i == len(labels) - 1
                else QMessageBox.ButtonRole.ActionRole)
        buttons.append(box.addButton(label, role))
    box.setDefaultButton(buttons[default])
    box.setEscapeButton(buttons[-1])
    box.exec()
    clicked = box.clickedButton()
    for index, button in enumerate(buttons):
        if button is clicked:
            return index
    return len(labels) - 1
