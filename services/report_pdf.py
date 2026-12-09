"""Branded PDF of a single cell report.

One template serves the dashboards, the web app and the mobile app, so a
report looks the same wherever it is downloaded. Brand: navy #10295B, gold
#C9A646, serif headings.
"""

import io
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.ext.asyncio import AsyncSession

from utils.helpers import REPORT_TZ

NAVY = colors.HexColor("#10295B")
GOLD = colors.HexColor("#C9A646")
INK = colors.HexColor("#1F2937")
MUTED = colors.HexColor("#6B7280")
RULE = colors.HexColor("#E5E7EB")
TINT = colors.HexColor("#F7F5EE")

LOGO = Path(__file__).resolve().parent.parent / "assets" / "brand" / "logo.jpg"
PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
# The document frame pads its content by 6pt on each side.
CONTENT_W = PAGE_W - 2 * MARGIN - 12
HEADER_H = 34 * mm

# Currencies shown without decimals (no minor unit in everyday use)
WHOLE_CURRENCIES = {"XAF", "XOF", "NGN", "UGX", "RWF", "BIF", "JPY", "KRW", "TZS", "KES"}

FINANCE_LABELS = (
    ("finance_offerings", "Offerings"),
    ("finance_tithes", "Tithes"),
    ("finance_thanksgiving", "Thanksgiving"),
    ("finance_seed", "Seed"),
    ("finance_partnership", "Partnership"),
    ("finance_first_fruits", "First fruits"),
)

REVIEW_LABELS = {
    "pending": "Awaiting review",
    "approved": "Approved",
    "changes_requested": "Changes requested",
}


def _style(name, **kw) -> ParagraphStyle:
    base = dict(fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK)
    base.update(kw)
    return ParagraphStyle(name, **base)


H2 = _style("h2", fontName="Times-Bold", fontSize=12.5, leading=16, textColor=NAVY,
            spaceBefore=10, spaceAfter=5)
BODY = _style("body")
SMALL = _style("small", fontSize=8, leading=10.5, textColor=MUTED)
LABEL = _style("label", fontSize=7.5, leading=10, textColor=MUTED)
VALUE = _style("value", fontName="Helvetica-Bold", fontSize=10, leading=13)
BIG = _style("big", fontName="Times-Bold", fontSize=18, leading=21, textColor=NAVY)
RIGHT = _style("right", alignment=TA_RIGHT)
RIGHT_BOLD = _style("right_bold", fontName="Helvetica-Bold", alignment=TA_RIGHT)


def money(amount: float, currency: str) -> str:
    if currency in WHOLE_CURRENCIES:
        return f"{currency} {amount:,.0f}"
    return f"{currency} {amount:,.2f}"


def _esc(text) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\n", "<br/>"))


def _date(value: Optional[str], fmt: str = "%A %d %B %Y") -> str:
    if not value:
        return "-"
    try:
        return date.fromisoformat(value[:10]).strftime(fmt)
    except ValueError:
        return value


def _datetime(value: Optional[str]) -> str:
    if not value:
        return "-"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(REPORT_TZ).strftime("%d %b %Y, %H:%M")
    except ValueError:
        return value


def _section(title: str) -> Paragraph:
    return Paragraph(_esc(title).upper(), H2)


def _grid(cells: list, columns: int) -> Table:
    """Label/value tiles laid out in a grid."""
    rows, row = [], []
    for label, value in cells:
        row.append([Paragraph(_esc(label).upper(), LABEL), Paragraph(_esc(value), VALUE)])
        if len(row) == columns:
            rows.append(row)
            row = []
    if row:
        row += [""] * (columns - len(row))
        rows.append(row)
    table = Table(rows, colWidths=[CONTENT_W / columns] * columns)
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return table


def _table(header: list, rows: list, widths: list) -> Table:
    data = [[Paragraph(f"<b>{_esc(h)}</b>", _style("th", fontSize=8, textColor=colors.white))
             for h in header]]
    data += [[Paragraph(_esc(c), BODY) for c in r] for r in rows]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, TINT]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _keep_heading(title: str, flowable) -> KeepTogether:
    """A section heading that never ends up alone at the bottom of a page."""
    return KeepTogether([_section(title), flowable])


def _text_block(title: str, text: Optional[str]) -> list:
    return [_keep_heading(title, Paragraph(_esc(text), BODY))] if text else []


def _finance_table(r: dict) -> Table:
    currency = r.get("currency") or "XAF"
    rows = [[Paragraph(label, BODY), Paragraph(money(r.get(key) or 0, currency), RIGHT)]
            for key, label in FINANCE_LABELS]
    rows.append([Paragraph("<b>Total</b>", BODY),
                 Paragraph(money(r.get("finance_total") or 0, currency), RIGHT_BOLD)])
    table = Table(rows, colWidths=[CONTENT_W * 0.6, CONTENT_W * 0.4])
    table.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -2), 0.5, RULE),
        ("LINEABOVE", (0, -1), (-1, -1), 1.2, GOLD),
        ("BACKGROUND", (0, -1), (-1, -1), TINT),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _photo_flowables(photos: list) -> list:
    """Photos side by side, with when and how each was taken."""
    cells = []
    width = (CONTENT_W - 6 * mm) / 2
    for photo in photos[:2]:
        try:
            img = Image(io.BytesIO(photo["bytes"]))
            ratio = img.imageHeight / float(img.imageWidth or 1)
            img.drawWidth, img.drawHeight = width, min(width * ratio, 85 * mm)
            if width * ratio > 85 * mm:
                img.drawWidth = 85 * mm / ratio
        except Exception:
            continue
        caption = []
        if photo.get("taken_at"):
            caption.append(f"Taken {_datetime(photo['taken_at'])}")
        if photo.get("source"):
            caption.append("camera" if photo["source"] == "camera" else "from gallery")
        cells.append([img, Paragraph(" · ".join(caption), SMALL)])
    if not cells:
        return []
    while len(cells) < 2:
        cells.append("")
    table = Table([cells], colWidths=[width + 3 * mm, width + 3 * mm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    return [_keep_heading("Meeting photos", table)]


def _build_story(r: dict, photos: list) -> list:
    story = []

    # ── Unit and meeting ─────────────────────────────────────────────────────
    story.append(_grid([
        ("Zone", r.get("zone_name") or "-"),
        ("Fellowship", r.get("fellowship_name") or "-"),
        ("Senior cell", r.get("senior_cell_name") or "-"),
        ("Cell", r.get("cell_name") or "-"),
        ("Cell leader", r.get("cell_leader_name") or "-"),
        ("Meeting date", _date(r.get("meeting_date"))),
        ("Meeting type", r.get("meeting_type") or "-"),
        ("Duration", f"{r['meeting_duration']} minutes" if r.get("meeting_duration") else "-"),
        ("Submitted", _datetime(r.get("submitted_at"))
         + (" (late)" if r.get("status") == "late" else "")),
    ], 3))
    story.append(Spacer(1, 2 * mm))

    # ── Headline numbers ─────────────────────────────────────────────────────
    currency = r.get("currency") or "XAF"
    headline = [
        ("Attendance", r.get("total_attendance", 0)),
        ("First timers", r.get("first_timers", 0)),
        ("Souls won", r.get("souls_won", 0)),
        ("Total giving", money(r.get("finance_total") or 0, currency)),
    ]
    tiles = Table(
        [[[Paragraph(_esc(v), BIG), Paragraph(_esc(k).upper(), LABEL)] for k, v in headline]],
        colWidths=[CONTENT_W / 4] * 4,
    )
    tiles.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), TINT),
        ("LINEABOVE", (0, 0), (-1, 0), 2, GOLD),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(tiles)

    # ── Attendance & outcomes ────────────────────────────────────────────────
    story.append(_section("Attendance and spiritual outcomes"))
    story.append(_grid([
        ("Total attendance", r.get("total_attendance", 0)),
        ("First timers", r.get("first_timers", 0)),
        ("New members", r.get("new_members", 0)),
        ("Members retained", r.get("souls_retained", 0)),
        ("Number saved", r.get("number_saved", 0)),
        ("Filled with the Holy Ghost", r.get("filled_holy_ghost", 0)),
        ("Souls won", r.get("souls_won", 0)),
        ("Souls on tracker", r.get("souls_on_tracker", 0)),
    ], 4))

    # ── Finances ─────────────────────────────────────────────────────────────
    story.append(KeepTogether([
        _section("Finances"),
        _finance_table(r),
        Spacer(1, 1.5 * mm),
        Paragraph(f"Collected by: {_esc(r.get('finance_collected_by') or '-')}", SMALL),
    ]))

    # ── Programme ────────────────────────────────────────────────────────────
    teachers = r.get("bible_class_teachers") or []
    if teachers:
        story.append(_keep_heading("Bible class teachers", Paragraph(_esc(", ".join(teachers)), BODY)))
    activities = r.get("activities") or []
    if activities:
        story.append(_keep_heading("Activities", _table(
            ["Activity", "Minutes", "Handled by"],
            [[a.get("activity_name", ""), a.get("duration_minutes") or "", a.get("handler") or ""]
             for a in activities],
            [CONTENT_W * 0.5, CONTENT_W * 0.15, CONTENT_W * 0.35],
        )))
    souls = r.get("soul_winning_records") or []
    if souls:
        story.append(_keep_heading("Soul winning records", _table(
            ["Name", "Phone", "First timer", "Follow-up", "Notes"],
            [[s.get("name", ""), s.get("phone") or "", "Yes" if s.get("is_first_timer") else "No",
              _date(s.get("follow_up_date"), "%d %b %Y") if s.get("follow_up_date") else "",
              s.get("response") or ""] for s in souls],
            [CONTENT_W * 0.25, CONTENT_W * 0.2, CONTENT_W * 0.13, CONTENT_W * 0.15, CONTENT_W * 0.27],
        )))

    # ── Notes ────────────────────────────────────────────────────────────────
    story += _text_block("Testimonies", r.get("testimonies"))
    story += _text_block("Challenges and prayer points", r.get("challenges"))
    story += _text_block("Plans for the month", r.get("monthly_plans"))
    story += _text_block("Other information", r.get("other_info"))
    story += _photo_flowables(photos)

    # ── Pastor's section ─────────────────────────────────────────────────────
    review = [Paragraph(f"<b>Review:</b> {REVIEW_LABELS.get(r.get('review_status'), '-')}"
                        + (f" by {_esc(r['reviewed_by_name'])}, {_datetime(r.get('reviewed_at'))}"
                           if r.get("reviewed_by_name") else ""), BODY)]
    if r.get("review_remark"):
        review.append(Paragraph(f"<b>Remark:</b> {_esc(r['review_remark'])}", BODY))
    if r.get("pastors_remarks"):
        review.append(Paragraph(f"<b>Pastor's remarks:</b> {_esc(r['pastors_remarks'])}", BODY))
    story.append(KeepTogether([_section("Pastor's section"), *review]))
    return story


def _page_decorations(r: dict, generated: str):
    def draw(canvas, doc):
        canvas.saveState()
        # Navy header band with logo, title and week
        canvas.setFillColor(NAVY)
        canvas.rect(0, PAGE_H - HEADER_H, PAGE_W, HEADER_H, stroke=0, fill=1)
        canvas.setFillColor(GOLD)
        canvas.rect(0, PAGE_H - HEADER_H - 1.2 * mm, PAGE_W, 1.2 * mm, stroke=0, fill=1)
        logo_size = 22 * mm
        if LOGO.exists():
            canvas.drawImage(str(LOGO), MARGIN, PAGE_H - HEADER_H + (HEADER_H - logo_size) / 2,
                             logo_size, logo_size, mask="auto")
        x = MARGIN + logo_size + 6 * mm
        canvas.setFillColor(GOLD)
        canvas.setFont("Helvetica-Bold", 7.5)
        canvas.drawString(x, PAGE_H - 12 * mm, "CELLYTICS  ·  BELIEVERS' LOVEWORLD")
        canvas.setFillColor(colors.white)
        canvas.setFont("Times-Bold", 19)
        canvas.drawString(x, PAGE_H - 20.5 * mm, "Cell Meeting Report")
        canvas.setFont("Helvetica", 9)
        canvas.drawString(
            x, PAGE_H - 26.5 * mm,
            f"{r.get('cell_name', '')}  ·  Week of {_date(r.get('week_start_date'), '%d %B %Y')}",
        )
        # Footer
        canvas.setStrokeColor(RULE)
        canvas.line(MARGIN, 13 * mm, PAGE_W - MARGIN, 13 * mm)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(MARGIN, 9 * mm, f"Generated by Cellytics on {generated}")
        canvas.drawRightString(PAGE_W - MARGIN, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()
    return draw


def build_report_pdf(report: dict, photos: Optional[list] = None) -> bytes:
    """Render a report (as serialised by routers.reports) to PDF bytes.

    `photos` is a list of {"bytes", "taken_at", "source"}.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=HEADER_H + 8 * mm, bottomMargin=18 * mm,
        title=f"Cell report - {report.get('cell_name', '')} - {report.get('meeting_date', '')}",
        author="Cellytics",
    )
    generated = datetime.now(REPORT_TZ).strftime("%d %b %Y, %H:%M")
    decorate = _page_decorations(report, generated)
    doc.build(_build_story(report, photos or []), onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()


async def render_report_pdf(session: AsyncSession, report: dict) -> bytes:
    """Load the report's photos and render it. Missing photos are skipped."""
    from routers.uploads import load_photo_bytes

    photos = []
    for photo in (report.get("photos") or [])[:2]:
        data = await load_photo_bytes(session, photo.get("url") or "")
        if data:
            photos.append({**photo, "bytes": data})
    return build_report_pdf(report, photos)
