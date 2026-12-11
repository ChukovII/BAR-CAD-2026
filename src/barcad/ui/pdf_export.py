"""Сохранение отчёта в PDF: HTML-текст отчёта раскладывается через QTextDocument,
а рисунок (схема и эпюры) рисуется из SVG и вставляется как изображение.

Страницы рисуются вручную (а не через QTextDocument.print_): print_ сам масштабирует
раскладку по DPI экрана и принтера, из-за чего ширину рисунка нельзя было предсказать, и он
обрезался справа. Здесь разрешение PDF = 96 dpi и раскладка текста привязана к тому же
устройству, поэтому 1 пиксель раскладки = 1 пиксель страницы, а ширина поля известна точно.

Таблица не должна разрываться между страницами: после раскладки измеряется положение блока
каждой таблицы (заголовок раздела или подпись + сама таблица); если блок пересекает границу
страницы и помещается на одной, перед ним ставится разрыв страницы, и раскладка повторяется.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QMarginsF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter,
                           QTextDocument, QTextTable)
from PySide6.QtSvg import QSvgRenderer

from ..core.model import Project
from ..postprocessor.fields import Analysis
from ..postprocessor.figure import build_figure_svg
from ..postprocessor.report import build_report_parts
from ..processor.results_file import Results

FIGURE_NAME = "report_figure"
FIGURE_FILL = 1.0           # доля ширины поля, которую занимает рисунок (рисунок строится ровно под неё)
FIGURE_SCALE = 2.5          # во сколько раз рисунок детальнее, чем его размер на странице
PDF_DPI = 96                # разрешение PDF: пиксель раскладки = пиксель страницы
PDF_BUILD = "pdf-2026-12-11a"   # метка версии кода: хранится в свойствах PDF (поле «Создано в»)
FOOTER_HEIGHT = 30          # место под номер страницы, пикселей
BODY_FONT = "Times New Roman"
BODY_SIZE = 12              # пунктов


def render_svg_to_image(svg: str, scale: float = FIGURE_SCALE) -> QImage:
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    size = renderer.defaultSize()
    image = QImage(int(size.width() * scale), int(size.height() * scale), QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter, QRectF(0, 0, image.width(), image.height()))
    finally:
        painter.end()
    return image


def _crossing_tables(document: QTextDocument, leads: list[str], body_h: float) -> list[int]:
    """Номера таблиц, чей блок (начало + таблица) пересекает границу страницы, хотя на странице
    поместился бы целиком."""
    layout = document.documentLayout()
    tables = [frame for frame in document.rootFrame().childFrames() if isinstance(frame, QTextTable)]
    tops: dict[int, float] = {}
    block = document.begin()
    while block.isValid():
        text = block.text().strip()
        for k, lead in enumerate(leads):
            if k not in tops and text.startswith(lead):
                tops[k] = layout.blockBoundingRect(block).top()
        block = block.next()
    crossing = []
    for k, table in enumerate(tables[:len(leads)]):
        rect = layout.frameBoundingRect(table)
        top = tops.get(k, rect.top())
        bottom = rect.bottom()
        if bottom - top > body_h:
            continue                                   # блок больше страницы: разрыв неизбежен
        if int(top // body_h) != int((bottom - 0.5) // body_h):
            crossing.append(k)
    return crossing


def export_report_pdf(path: str, project: Project, results: Results, analysis: Analysis,
                      project_name: str = "") -> None:
    """Записывает отчёт в PDF (A4, поля 20 мм слева и 15 мм с остальных сторон, номера страниц внизу)."""
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(20, 15, 15, 15), QPageLayout.Unit.Millimeter)
    writer.setResolution(PDF_DPI)
    writer.setCreator(f"BarCAD {PDF_BUILD}")
    writer.setTitle(project.title or project_name or "Отчёт по расчёту")

    page_w = float(writer.width())                          # ширина поля, пикселей
    page_h = float(writer.height())
    body_h = page_h - FOOTER_HEIGHT                         # высота текста на странице

    figure_width = int(page_w * FIGURE_FILL)
    # рисунок строится сразу в ширину поля: 1 единица SVG = 1 пиксель страницы, шрифты не масштабируются
    image = render_svg_to_image(build_figure_svg(project, results.displacements, width=figure_width))

    document = QTextDocument()
    document.documentLayout().setPaintDevice(writer)        # раскладка в тех же пикселях
    document.setDefaultFont(QFont(BODY_FONT, BODY_SIZE))
    document.setDocumentMargin(0)
    document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(FIGURE_NAME), image)
    figure_html = f'<img src="{FIGURE_NAME}" width="{figure_width}">'

    page_breaks: set[int] = set()
    for _ in range(12):                                     # каждый проход добавляет не более одного разрыва
        html, leads = build_report_parts(project, results, analysis, project_name, figure_html=figure_html,
                                         for_pdf=True, page_breaks=frozenset(page_breaks))
        document.setPageSize(QSizeF(page_w, body_h))
        document.setHtml(html)
        document.setPageSize(QSizeF(page_w, body_h))
        crossing = [k for k in _crossing_tables(document, leads, body_h) if k not in page_breaks]
        if not crossing:
            break
        page_breaks.add(crossing[0])

    painter = QPainter(writer)
    try:
        painter.setFont(QFont(BODY_FONT, 10))
        pages = max(document.pageCount(), 1)
        for page in range(pages):
            if page:
                writer.newPage()
            painter.save()
            painter.translate(0, -page * body_h)
            document.drawContents(painter, QRectF(0, page * body_h, page_w, body_h))
            painter.restore()
            footer = QRectF(0, body_h, page_w, FOOTER_HEIGHT)
            painter.setPen(Qt.GlobalColor.black)
            painter.drawText(footer, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter),
                             str(page + 1))
    finally:
        painter.end()
