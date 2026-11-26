"""Сохранение отчёта в PDF: HTML-текст отчёта раскладывается через QTextDocument,
а рисунок (схема и эпюры) рисуется из SVG и вставляется как изображение.

Страницы рисуются вручную (а не через QTextDocument.print_): print_ сам масштабирует
раскладку по DPI экрана и принтера, из-за чего ширину рисунка нельзя было предсказать, и он
обрезался справа. Здесь разрешение PDF = 96 dpi и раскладка текста привязана к тому же
устройству, поэтому 1 пиксель раскладки = 1 пиксель страницы, а ширина поля известна точно.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QMarginsF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter,
                           QTextDocument)
from PySide6.QtSvg import QSvgRenderer

from ..core.model import Project
from ..postprocessor.fields import Analysis
from ..postprocessor.figure import build_figure_svg
from ..postprocessor.report import build_report_html
from ..processor.results_file import Results

FIGURE_NAME = "report_figure"
FIGURE_FILL = 0.98          # доля ширины поля, которую занимает рисунок
FIGURE_SCALE = 2.0          # во сколько раз рисунок детальнее, чем его размер на странице
PDF_DPI = 96                # разрешение PDF: пиксель раскладки = пиксель страницы
PDF_BUILD = "pdf-2026-11-26a"   # метка версии кода: видна в углу страницы и в свойствах PDF
FOOTER_HEIGHT = 28          # место под номер страницы, пикселей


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


def export_report_pdf(path: str, project: Project, results: Results, analysis: Analysis,
                      project_name: str = "") -> None:
    """Записывает отчёт в PDF (A4, поля 15 мм, номера страниц внизу)."""
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    writer.setResolution(PDF_DPI)
    writer.setCreator(f"BarCAD {PDF_BUILD}")
    writer.setTitle(project.title or project_name or "Отчёт по расчёту")

    page_w = float(writer.width())                          # ширина поля, пикселей
    page_h = float(writer.height())
    body_h = page_h - FOOTER_HEIGHT                         # высота текста на странице

    image = render_svg_to_image(build_figure_svg(project, results.displacements))
    figure_width = int(page_w * FIGURE_FILL)

    document = QTextDocument()
    document.documentLayout().setPaintDevice(writer)        # раскладка в тех же пикселях
    document.setDefaultFont(QFont("Arial", 10))
    document.setDocumentMargin(0)
    document.addResource(QTextDocument.ResourceType.ImageResource, QUrl(FIGURE_NAME), image)
    document.setPageSize(QSizeF(page_w, body_h))
    document.setHtml(build_report_html(
        project, results, analysis, project_name,
        figure_html=f'<img src="{FIGURE_NAME}" width="{figure_width}">', for_pdf=True))
    document.setPageSize(QSizeF(page_w, body_h))

    painter = QPainter(writer)
    try:
        painter.setFont(QFont("Arial", 9))
        pages = max(document.pageCount(), 1)
        for page in range(pages):
            if page:
                writer.newPage()
            painter.save()
            painter.translate(0, -page * body_h)
            document.drawContents(painter, QRectF(0, page * body_h, page_w, body_h))
            painter.restore()
            footer = QRectF(0, body_h, page_w, FOOTER_HEIGHT)
            flags = Qt.AlignmentFlag.AlignVCenter
            painter.drawText(footer, int(flags | Qt.AlignmentFlag.AlignRight), str(page + 1))
            painter.setPen(Qt.GlobalColor.gray)
            painter.drawText(footer, int(flags | Qt.AlignmentFlag.AlignLeft), PDF_BUILD)
            painter.setPen(Qt.GlobalColor.black)
    finally:
        painter.end()
