"""Папки по умолчанию для диалогов открытия и сохранения.

Сначала используется папка «Загрузки», затем – папка, которую пользователь выбрал в
последний раз (запоминается в сессии).
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QStandardPaths


def downloads_dir() -> str:
    path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    return path if path else str(Path.home())


def start_dir(session) -> str:
    folder = session.last_dir
    return folder if folder and os.path.isdir(folder) else downloads_dir()


def suggest_path(session, filename: str) -> str:
    """Полный путь для предлагаемого имени файла в папке по умолчанию."""
    return os.path.join(start_dir(session), filename)


def remember_dir(session, path: str) -> None:
    """Запоминает папку, в которую (или из которой) пользователь только что сохранил файл."""
    session.last_dir = str(Path(path).parent)
