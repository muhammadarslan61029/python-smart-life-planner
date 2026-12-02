"""PDFReportGenerator: renders report data into professional multi-page PDFs (ReportLab).

The generator only formats data it is given (see ``services/report_generator.py``), so
every number in a PDF is the same number the application calculated.
"""
from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate, Frame, HRFlowable, KeepTogether, PageTemplate, Paragraph, Spacer, Table, TableStyle,
)

from models.developer import DeveloperConfig
from utils.calculations import format_pkr
from utils.errors import ConfigError, ReportGenerationError

PRIMARY = colors.HexColor("#0f766e")
DARK = colors.HexColor("#134e4a")
LIGHT = colors.HexColor("#ecfdf5")
STRIPE = colors.HexColor("#f8fafc")
GREY = colors.HexColor("#64748b")
BORDER = colors.HexColor("#cbd5e1")
GOOD = colors.HexColor("#15803d")
WARN = colors.HexColor("#b45309")
BAD = colors.HexColor("#b91c1c")

STATUS_COLORS = {"Within Budget": GOOD, "Exactly Within Budget": WARN, "Over Budget": BAD,
                 "Over budget": BAD, "On budget": WARN, "Under budget": GOOD, "Not used": GREY}


def _esc(value) -> str:
    return escape(str(value))


def _styles() -> dict:
    base = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle("brand", parent=base["Title"], fontSize=24, textColor=PRIMARY,
                                spaceAfter=2, alignment=0, leading=28),
        "title": ParagraphStyle("title", parent=base["Heading1"], fontSize=17, textColor=DARK,
                                spaceAfter=6, leading=21),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=12.5, textColor=PRIMARY,
                             spaceBefore=12, spaceAfter=5, leading=15, keepWithNext=1),
        "body": ParagraphStyle("body", parent=base["BodyText"], fontSize=9.5, leading=13),
        "small": ParagraphStyle("small", parent=base["BodyText"], fontSize=8, leading=10.5, textColor=GREY),
        "cell": ParagraphStyle("cell", parent=base["BodyText"], fontSize=9, leading=11.5),
        "cell_r": ParagraphStyle("cell_r", parent=base["BodyText"], fontSize=9, leading=11.5, alignment=TA_RIGHT),
        "cell_b": ParagraphStyle("cell_b", parent=base["BodyText"], fontSize=9, leading=11.5,
                                 fontName="Helvetica-Bold"),
        "cell_br": ParagraphStyle("cell_br", parent=base["BodyText"], fontSize=9, leading=11.5,
                                  fontName="Helvetica-Bold", alignment=TA_RIGHT),
        "head": ParagraphStyle("head", parent=base["BodyText"], fontSize=9, leading=11.5,
                               fontName="Helvetica-Bold", textColor=colors.white),
        "head_r": ParagraphStyle("head_r", parent=base["BodyText"], fontSize=9, leading=11.5,
                                 fontName="Helvetica-Bold", textColor=colors.white, alignment=TA_RIGHT),
        "day": ParagraphStyle("day", parent=base["BodyText"], fontSize=10, leading=13,
                              fontName="Helvetica-Bold", textColor=DARK),
        "center": ParagraphStyle("center", parent=base["BodyText"], alignment=TA_CENTER, fontSize=10),
    }


def _make_canvas_class(developer: DeveloperConfig, report_id: str):
    """Canvas that stamps the developer footer and 'Page X of Y' on EVERY page."""

    class FooterCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_states = []

        def showPage(self):
            self._saved_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved_states)
            for state in self._saved_states:
                self.__dict__.update(state)
                self._draw_footer(total)
                super().showPage()
            super().save()

        def _draw_footer(self, total_pages: int):
            width, _ = A4
            self.saveState()
            self.setStrokeColor(BORDER)
            self.setLineWidth(0.6)
            self.line(18 * mm, 21 * mm, width - 18 * mm, 21 * mm)
            self.setFont("Helvetica", 8)
            self.setFillColor(GREY)
            self.drawString(18 * mm, 16.5 * mm, developer.footer_text())
            self.drawString(18 * mm, 12 * mm, f"Smart Life Planner  |  Report ID: {report_id}")
            self.drawRightString(width - 18 * mm, 12 * mm, f"Page {self._pageNumber} of {total_pages}")
            self.restoreState()

    return FooterCanvas


def _table(data, col_widths, header=True, zebra=True, extra=None, align_right_cols=()):
    table = Table(data, colWidths=col_widths, repeatRows=1 if header else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), PRIMARY))
    if zebra:
        for row in range(1 if header else 0, len(data)):
            if row % 2 == 0:
                style.append(("BACKGROUND", (0, row), (-1, row), STRIPE))
    style.extend(extra or [])
    table.setStyle(TableStyle(style))
    return table


class PDFReportGenerator:
    """Builds trip and monthly-budget PDFs. Requires valid developer information."""

    def __init__(self, developer: DeveloperConfig | None):
        self.developer = developer
        self.styles = _styles()

    # ---- public API ---------------------------------------------------------------------------
    def build_trip_pdf(self, data: dict) -> bytes:
        return self._build(data, self._trip_story)

    def build_budget_pdf(self, data: dict) -> bytes:
        return self._build(data, self._budget_story)

    @staticmethod
    def write_unique(directory, stem: str, content: bytes) -> Path:
        """Write ``content`` to a new file; never overwrites an existing report."""
        directory = Path(directory)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            counter = 0
            while True:
                name = f"{stem}.pdf" if counter == 0 else f"{stem}_{counter}.pdf"
                path = directory / name
                try:
                    with path.open("xb") as handle:       # 'x' = fail if the file already exists
                        handle.write(content)
                    return path
                except FileExistsError:
                    counter += 1
        except OSError as exc:
            raise ReportGenerationError(f"Could not save the PDF: {exc}") from exc

    # ---- document assembly ---------------------------------------------------------------------
    def _build(self, data: dict, story_builder) -> bytes:
        if self.developer is None:
            raise ConfigError("Developer information is missing, so a PDF cannot be generated.")
        if not isinstance(data, dict) or "report_id" not in data:
            raise ReportGenerationError("Invalid report data.")
        buffer = io.BytesIO()
        try:
            doc = BaseDocTemplate(
                buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                topMargin=16 * mm, bottomMargin=26 * mm,
                title=f"{data.get('title', 'Report')} - {data['report_id']}",
                author=self.developer.developer_name, subject="Smart Life Planner report")
            frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
            doc.addPageTemplates([PageTemplate(id="main", frames=[frame])])
            doc.build(story_builder(data, doc.width),
                      canvasmaker=_make_canvas_class(self.developer, data["report_id"]))
        except (ConfigError, ReportGenerationError):
            raise
        except Exception as exc:  # reportlab/KeyError/TypeError -> one friendly error type
            raise ReportGenerationError(f"PDF generation failed: {exc}") from exc
        return buffer.getvalue()

    # ---- shared blocks --------------------------------------------------------------------------
    def _header(self, data: dict, width: float) -> list:
        s = self.styles
        meta = [
            [Paragraph("Report ID", s["cell_b"]), Paragraph(_esc(data["report_id"]), s["cell"]),
             Paragraph("Generated", s["cell_b"]),
             Paragraph(_esc(f"{data['generated_date']} {data['generated_time']} ({data['timezone']})"), s["cell"])],
        ]
        table =_table(meta, [width * 0.17, width * 0.33, width * 0.15, width * 0.35], header=False, zebra=False,
                       extra=[("BACKGROUND", (0, 0), (0, 0), LIGHT), ("BACKGROUND", (2, 0), (2, 0), LIGHT)])
        return [Paragraph("Smart Life Planner", s["brand"]),
                Paragraph(_esc(data["title"]), s["title"]),
                HRFlowable(width="100%", thickness=1.4, color=PRIMARY, spaceAfter=8),
                table]

    def _kv(self, rows, width, key_ratio=0.34) -> Table:
        s = self.styles
        data = [[Paragraph(_esc(k), s["cell_b"]), Paragraph(_esc(v), s["cell"])] for k, v in rows]
        return _table(data, [width * key_ratio, width * (1 - key_ratio)], header=False, zebra=False,
                      extra=[("BACKGROUND", (0, 0), (0, -1), LIGHT)])

    # ---- trip report -----------------------------------------------------------------------------
    def _trip_story(self, d: dict, width: float) -> list:
        s = self.styles
        story = self._header(d, width)
        story += [Paragraph("Trip Details", s["h2"]), self._kv(d["details"], width)]

        rows = [[Paragraph("Cost item", s["head"]), Paragraph("Calculation basis", s["head"]),
                 Paragraph("Amount", s["head_r"])]]
        for label, basis, amount in d["costs"]:
            rows.append([Paragraph(_esc(label), s["cell"]), Paragraph(_esc(basis), s["cell"]),
                         Paragraph(format_pkr(amount), s["cell_r"])])
        rows.append([Paragraph("Subtotal (before emergency allowance)", s["cell_b"]), "",
                     Paragraph(format_pkr(d["subtotal"]), s["cell_br"])])
        rows.append([Paragraph(_esc(f"Emergency allowance ({d['emergency_percent']:g}%)"), s["cell"]), "",
                     Paragraph(format_pkr(d["emergency_allowance"]), s["cell_r"])])
        rows.append([Paragraph("TOTAL ESTIMATED COST", s["cell_b"]), "",
                     Paragraph(format_pkr(d["total"]), s["cell_br"])])
        last = len(rows) - 1
        story += [Paragraph("Cost Breakdown", s["h2"]),
                  _table(rows, [width * 0.30, width * 0.45, width * 0.25],
                         extra=[("BACKGROUND", (0, last), (-1, last), LIGHT),
                                ("LINEABOVE", (0, last), (-1, last), 1, PRIMARY)])]

        status_color = STATUS_COLORS.get(d["status"], DARK)
        status_style = ParagraphStyle("status", parent=s["cell_b"], textColor=status_color)
        balance_label = "Shortage" if d["shortage"] > 0 else "Remaining balance"
        balance_value = d["shortage"] if d["shortage"] > 0 else d["remaining"]
        summary = [
            [Paragraph("Available budget", s["cell_b"]), Paragraph(format_pkr(d["budget"]), s["cell_r"])],
            [Paragraph("Total estimated cost", s["cell_b"]), Paragraph(format_pkr(d["total"]), s["cell_r"])],
            [Paragraph("Cost per person", s["cell_b"]), Paragraph(format_pkr(d["cost_per_person"]), s["cell_r"])],
            [Paragraph(balance_label, s["cell_b"]), Paragraph(format_pkr(balance_value), s["cell_r"])],
            [Paragraph("Final feasibility status", s["cell_b"]), Paragraph(_esc(d["status"]), status_style)],
        ]
        story += [Paragraph("Budget Summary", s["h2"]),
                  _table(summary, [width * 0.5, width * 0.5], header=False, zebra=False,
                         extra=[("BACKGROUND", (0, 0), (0, -1), LIGHT), ("ALIGN", (1, 4), (1, 4), "RIGHT")]),
                  Spacer(1, 4), Paragraph(_esc(d["status_message"]), s["body"])]

        heading = [Paragraph("Day-wise Itinerary", s["h2"])]   # stays together with Day 1 (no orphaned heading)
        for day in d["itinerary"]:
            lines = heading + [Paragraph(_esc(f"Day {day['day']}: {day['title']}"), s["day"])]
            heading = []
            lines += [Paragraph("&bull; " + _esc(item), s["body"]) for item in day["activities"]]
            lines.append(Paragraph(_esc(f"Accommodation: {day['accommodation']}"), s["small"]))
            lines.append(Spacer(1, 7))
            story.append(KeepTogether(lines))
        story += [Spacer(1, 6), HRFlowable(width="100%", thickness=0.5, color=BORDER),
                  Paragraph(_esc(d["disclaimer"]), s["small"])]
        return story

    # ---- monthly budget report ---------------------------------------------------------------------
    def _budget_story(self, d: dict, width: float) -> list:
        s = self.styles
        story = self._header(d, width)
        story += [Paragraph("Budget Overview", s["h2"]), self._kv([
            ("Budget month", d["month"]), ("Budget type", d["budget_type"]),
            ("Total available amount", format_pkr(d["total_available"])),
            ("Total planned expenses", format_pkr(d["total_planned"])),
            ("Total actual expenses", format_pkr(d["total_actual"])),
            ("Remaining balance", format_pkr(d["remaining_balance"])),
            ("Savings", f"{format_pkr(d['savings'])} ({d['savings_percentage']:.2f}% of available amount)"),
            ("Unallocated amount", format_pkr(d["unallocated"]) + (" (plan exceeds available amount)"
                                                                    if d["over_allocated"] else "")),
        ], width)]

        rows = [[Paragraph("Category", s["head"]), Paragraph("Planned", s["head_r"]),
                 Paragraph("Actual", s["head_r"]), Paragraph("Difference", s["head_r"]),
                 Paragraph("Status", s["head"])]]
        extra = []
        for index, row in enumerate(d["rows"], start=1):
            color = STATUS_COLORS.get(row["status"], DARK)
            rows.append([Paragraph(_esc(row["category"]), s["cell"]),
                         Paragraph(format_pkr(row["planned"]), s["cell_r"]),
                         Paragraph(format_pkr(row["actual"]), s["cell_r"]),
                         Paragraph(format_pkr(row["difference"]), s["cell_r"]),
                         Paragraph(_esc(row["status"]), s["cell"])])
            extra.append(("TEXTCOLOR", (4, index), (4, index), color))
        rows.append([Paragraph("TOTAL", s["cell_b"]), Paragraph(format_pkr(d["total_planned"]), s["cell_br"]),
                     Paragraph(format_pkr(d["total_actual"]), s["cell_br"]),
                     Paragraph(format_pkr(d["total_difference"]), s["cell_br"]), ""])
        last = len(rows) - 1
        extra += [("BACKGROUND", (0, last), (-1, last), LIGHT), ("LINEABOVE", (0, last), (-1, last), 1, PRIMARY)]
        story += [Paragraph("Category-wise Planned vs Actual", s["h2"]),
                  _table(rows, [width * 0.30, width * 0.18, width * 0.18, width * 0.18, width * 0.16], extra=extra),
                  Paragraph("Difference = planned minus actual. A negative difference means the category was overspent.",
                            s["small"])]

        story.append(Paragraph("Overspending Analysis", s["h2"]))
        if d["overspent"]:
            over_rows = [[Paragraph("Category", s["head"]), Paragraph("Planned", s["head_r"]),
                          Paragraph("Actual", s["head_r"]), Paragraph("Over by", s["head_r"])]]
            for row in d["overspent"]:
                over_rows.append([Paragraph(_esc(row["category"]), s["cell"]),
                                  Paragraph(format_pkr(row["planned"]), s["cell_r"]),
                                  Paragraph(format_pkr(row["actual"]), s["cell_r"]),
                                  Paragraph(format_pkr(row["over_by"]), s["cell_r"])])
            story.append(_table(over_rows, [width * 0.4, width * 0.2, width * 0.2, width * 0.2]))
        else:
            story.append(Paragraph("No category exceeded its planned amount.", s["body"]))
        if d["overall_overspend"] > 0:
            story.append(Paragraph(_esc(f"Overall overspending: total spending exceeds the available amount by "
                                        f"{format_pkr(d['overall_overspend'])}."), s["body"]))

        story.append(Paragraph("Expense Records", s["h2"]))
        if d["expenses"]:
            exp_rows = [[Paragraph("Date", s["head"]), Paragraph("ID", s["head"]),
                         Paragraph("Category", s["head"]), Paragraph("Description", s["head"]),
                         Paragraph("Amount", s["head_r"])]]
            for e in d["expenses"]:
                exp_rows.append([Paragraph(_esc(e["date"]), s["cell"]), Paragraph(_esc(e["expense_id"]), s["cell"]),
                                 Paragraph(_esc(e["category"]), s["cell"]), Paragraph(_esc(e["description"]), s["cell"]),
                                 Paragraph(format_pkr(e["amount"]), s["cell_r"])])
            story.append(_table(exp_rows, [width * 0.14, width * 0.14, width * 0.24, width * 0.30, width * 0.18]))
        else:
            story.append(Paragraph("No expenses have been recorded for this month.", s["body"]))
        return story
