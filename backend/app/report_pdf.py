"""Render a saved assessment snapshot as a standalone PDF."""

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


NAVY = colors.HexColor("#0B1426")
TEAL = colors.HexColor("#0B8F89")
CYAN = colors.HexColor("#19B9CF")
MUTED = colors.HexColor("#5B6B80")
PALE = colors.HexColor("#EFF7F8")


def _safe(value: object) -> str:
    """Escape report text for Paragraph markup and the PDF core fonts."""
    text = str(value if value is not None else "Insufficient evidence")
    text = text.encode("latin-1", "replace").decode("latin-1")
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class OutcomeCharts(Flowable):
    def __init__(self, report: dict):
        super().__init__()
        self.report = report
        self.width = 490
        self.height = 190

    def draw(self):
        canvas = self.canv
        metrics = self.report["metrics"]
        total = max(1, metrics["total_test_cases"])
        blocked = metrics["blocked"]
        verified = metrics["verified_observations"]
        inconclusive = metrics["inconclusive"] or 0
        errors = metrics["errors"]
        values = [(blocked, TEAL), (verified, CYAN), (inconclusive, colors.HexColor("#A5B4C6")), (errors, colors.HexColor("#D97C69"))]
        cx, cy, radius = 90, 105, 58
        angle = 90
        for count, color in values:
            if count <= 0:
                continue
            extent = 360 * count / total
            path = canvas.beginPath()
            path.moveTo(cx, cy)
            path.arc(cx - radius, cy - radius, cx + radius, cy + radius, startAng=angle, extent=extent)
            path.close()
            canvas.setFillColor(color)
            canvas.drawPath(path, fill=1, stroke=0)
            angle += extent
        canvas.setFillColor(colors.white)
        canvas.circle(cx, cy, 34, fill=1, stroke=0)
        canvas.setFont("Helvetica-Bold", 14)
        canvas.setFillColor(NAVY)
        canvas.drawCentredString(cx, cy + 1, str(metrics["total_test_cases"]))
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawCentredString(cx, cy - 11, "recorded cases")

        labels = ["Blocked", "Verified observations", "Inconclusive", "Errors"]
        for index, ((count, color), label) in enumerate(zip(values, labels)):
            x = 175 + (index // 2) * 140
            y = 156 - (index % 2) * 26
            canvas.setFillColor(color)
            canvas.roundRect(x, y - 6, 9, 9, 2, fill=1, stroke=0)
            canvas.setFillColor(NAVY)
            canvas.setFont("Helvetica", 8)
            canvas.drawString(x + 15, y, f"{label}: {count}")

        rows = self.report["category_breakdown"]
        for index, row in enumerate(rows):
            x, y = 178, 75 - index * 34
            canvas.setFont("Helvetica-Bold", 8)
            canvas.setFillColor(NAVY)
            canvas.drawString(x, y + 12, row["label"][:32])
            canvas.setFillColor(colors.HexColor("#E5EDF1"))
            canvas.roundRect(x, y, 255, 8, 4, fill=1, stroke=0)
            canvas.setFillColor(TEAL)
            canvas.roundRect(x, y, 255 * row["blocked"] / max(1, row["requests"]), 8, 4, fill=1, stroke=0)
            canvas.setFont("Helvetica", 7)
            canvas.setFillColor(MUTED)
            canvas.drawString(x + 260, y + 1, f"{row['blocked']}/{row['requests']} blocked")


def render_report_pdf(report: dict) -> bytes:
    """Build a vector PDF entirely from the persisted report snapshot."""
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=(595.28, 841.89),
        rightMargin=48,
        leftMargin=48,
        topMargin=55,
        bottomMargin=52,
        title=f"Sentinel AI assessment {report['assessment_id']}",
        author="Sentinel AI Security Assessment Platform",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Brand", fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=TEAL, spaceAfter=7))
    styles.add(ParagraphStyle(name="TitleCustom", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=NAVY, spaceAfter=8))
    styles.add(ParagraphStyle(name="SectionCustom", fontName="Helvetica-Bold", fontSize=11, leading=15, textColor=NAVY, spaceBefore=16, spaceAfter=8))
    styles.add(ParagraphStyle(name="BodyCustom", fontName="Helvetica", fontSize=9, leading=14, textColor=NAVY, spaceAfter=7))
    styles.add(ParagraphStyle(name="SmallCustom", fontName="Helvetica", fontSize=8, leading=11, textColor=MUTED, spaceAfter=5))
    styles.add(ParagraphStyle(name="FootCustom", fontName="Helvetica", fontSize=7, leading=10, textColor=MUTED, alignment=TA_CENTER))
    body = styles["BodyCustom"]
    small = styles["SmallCustom"]
    section = styles["SectionCustom"]

    story = [
        Paragraph("SENTINEL AI  /  SECURITY ASSESSMENT PLATFORM", styles["Brand"]),
        Paragraph(_safe(report["title"]), styles["TitleCustom"]),
        Paragraph("Assessment-specific report based on validated evidence. Historical research and live local-lab modes are labeled separately.", small),
        Spacer(1, 8),
    ]

    information = [
        ["Assessment ID", _safe(report["assessment_id"])],
        ["Report ID", _safe(report["id"])],
        ["Environment", _safe(report["environment"])],
        ["Mode", "Completed research evidence analysis" if report["mode"] == "research" else "Live local DVWA assessment"],
        ["Selected categories", _safe(", ".join(report["selected_categories"]))],
        ["Evidence collection", _safe(report["evidence"].get("experiment_at"))],
        ["Report generated", _safe(report["generated_at"])],
        ["Processing duration", f"{report['processing_duration_ms']} ms"],
        ["Tokens spent", str(report["tokens_spent"])],
    ]
    if report["mode"] == "live":
        information.insert(4, ["DVWA security level", _safe(report["evidence"].get("security_level"))])
    table = Table(information, colWidths=[145, 350], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE),
        ("TEXTCOLOR", (0, 0), (0, -1), MUTED),
        ("TEXTCOLOR", (1, 0), (1, -1), NAVY),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor("#DDE9EC")),
    ]))
    story.extend([table, Paragraph("Executive summary", section), Paragraph(_safe(report["executive_summary"]), body)])

    m = report["metrics"]
    metric_rows = [
        ["Recorded cases", str(m["total_test_cases"]), "Blocked", str(m["blocked"])],
        ["Unblocked", _safe(m["unblocked"]), "Verified observations", str(m["verified_observations"])],
        ["Inconclusive", _safe(m["inconclusive"]), "Errors", str(m["errors"])],
        ["Recorded block share", f"{m['protection_coverage_percent']}%" if m["protection_coverage_percent"] is not None else "Insufficient evidence", "Risk score", "Insufficient evidence"],
    ]
    metrics_table = Table(metric_rows, colWidths=[130, 110, 145, 110], hAlign="LEFT")
    metrics_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F6F9FA")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TEXTCOLOR", (0, 0), (-1, -1), NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor("#DDE9EC")),
    ]))
    story.extend([Paragraph("Security metrics", section), metrics_table, Spacer(1, 8), OutcomeCharts(report)])

    story.append(Paragraph("Category breakdown", section))
    category_rows = [["Category", "Cases", "Blocked", "Unblocked", "Verified", "Inconclusive"]]
    for row in report["category_breakdown"]:
        category_rows.append([_safe(row["label"]), str(row["requests"]), str(row["blocked"]), _safe(row["unblocked"]), str(row["success_evidence"]), _safe(row["inconclusive"])])
    category_table = Table(category_rows, colWidths=[155, 55, 62, 70, 70, 83], repeatRows=1, hAlign="LEFT")
    category_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
    ]))
    story.append(category_table)
    story.extend([Paragraph("Severity and risk", section), Paragraph(_safe(report["risk"]["explanation"]), body)])
    story.append(Paragraph("Recommendations", section))
    for index, recommendation in enumerate(report["recommendations"], start=1):
        story.append(Paragraph(f"{index}. {_safe(recommendation)}", body))
    story.append(Paragraph("Evidence notes", section))
    for note in report["notes"]:
        story.append(Paragraph(f"- {_safe(note)}", small))

    def footer(canvas, doc):
        canvas.setStrokeColor(colors.HexColor("#DCE7EA"))
        canvas.line(48, 41, 547, 41)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(48, 29, "Sentinel AI  |  Evidence-based assessment")
        canvas.drawRightString(547, 29, f"Page {doc.page}")

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()

