"""Render a single approved snapshot entirely in memory. No external resources."""

from collections import defaultdict
from html import escape
from io import BytesIO
from zoneinfo import ZoneInfo

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from weasyprint import HTML

FONT = "Noto Sans Malayalam"


def clock(ms):
    seconds = ms // 1000
    return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}.{ms % 1000:03}"


def layout(item, revision, draft, outputs, lines):
    local = item.recorded_at.astimezone(ZoneInfo(item.time_zone))
    mode = "Lecture notes" if item.mode == "academic" else "Meeting minutes"
    result = [
        ("brand", "MozhiPin AI   /   " + mode),
        ("title", item.title),
        (
            "meta",
            f"{local:%d %b %Y · %H:%M} · {item.time_zone}   /   {clock(item.media.duration_ms)}   /   Revision {revision.number} · Edition {draft.edition}",
        ),
    ]
    sections = defaultdict(list)
    for output in outputs:
        if output["approval"] == "approved" and output["validation"] != "invalid":
            sections[output["label"]].append(output)
    for label, claims in sections.items():
        result.append(("heading", label))
        for c in claims:
            if c["question"]:
                result.append(("strong", c["question"]))
            t = c["task"]
            if t:
                result.append(("strong", t["title"]))
                if t["description"] and t["description"] != t["title"]:
                    result.append(("body", t["description"]))
                details = [t["progress"].replace("_", " ").capitalize()]
                if t["assignee"]:
                    details.append("Assigned to " + t["assignee"])
                if t["priority"]:
                    details.append("Priority · " + t["priority"])
                if t["confirmed_date"]:
                    details.append("Confirmed due " + t["confirmed_date"].isoformat())
                result.append(("body", "   /   ".join(details)))
            else:
                result.append(("body", c["content"]))
            result.append(
                (
                    "meta",
                    "Source   "
                    + "   ·   ".join(
                        clock(s["start_ms"]) + "–" + clock(s["end_ms"])
                        for s in c["sources"]
                    ),
                )
            )
    if lines:
        result.append(("heading", "Transcript · revision " + str(revision.number)))
        for s in lines:
            result.append(
                ("meta", clock(s.start_ms) + "   " + (s.speaker or "Unknown"))
            )
            result.append(("body", s.text))
    return result


STYLE = """
@page { size:A4; margin:21mm 20mm 23mm;
 @bottom-left {content:"MozhiPin AI   /   Reviewed"; color:#64748b; font:9pt sans-serif}
 @bottom-right {content:counter(page) " / " counter(pages); font:9pt sans-serif} }
body {font:11pt/1.65 "Noto Sans","Noto Sans Malayalam",sans-serif;color:#17233a}
p {white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 4pt;orphans:2;widows:2}
.brand,.heading,.strong,.title {font-weight:700;break-after:avoid}
.brand {color:#0f766e;border-bottom:2pt solid #14b8a6;padding-bottom:6pt}
.title {font-size:22pt;line-height:1.35;margin-top:12pt}
.heading {font-size:14pt;color:#4f46e5;margin:15pt 0 6pt}
.meta {color:#475569;font-size:9pt;margin-bottom:8pt}
"""


def render(blocks, fmt):
    if fmt == "pdf":
        html = "".join(f'<p class="{kind}">{escape(text)}</p>' for kind, text in blocks)
        return HTML(
            string="<meta charset=utf-8><style>" + STYLE + "</style>" + html
        ).write_pdf()
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin = section.right_margin = Mm(21)
    footer = section.footer.paragraphs[0]
    footer.add_run(
        "MozhiPin AI    /    Reviewed                                       Page "
    )
    for field in ("PAGE", "NUMPAGES"):
        if field == "NUMPAGES":
            footer.add_run(" of ")
        el = OxmlElement("w:fldSimple")
        el.set(qn("w:instr"), field)
        footer._p.append(el)
    for kind, value in blocks:
        p = document.add_paragraph()
        p.paragraph_format.keep_with_next = kind in (
            "heading",
            "strong",
            "title",
            "brand",
        )
        p.paragraph_format.space_before = Pt(10 if kind == "heading" else 0)
        p.paragraph_format.space_after = Pt(5)
        run = p.add_run("".join(c for c in value if ord(c) >= 32 or c in "\n\t"))
        run.bold = kind in ("title", "heading", "strong", "brand")
        run.font.size = Pt({"heading": 14, "title": 22, "meta": 9}.get(kind, 11))
        run.font.color.rgb = RGBColor.from_string(
            {"heading": "4F46E5", "brand": "0F766E", "meta": "475569"}.get(
                kind, "17233A"
            )
        )
        run.font.name = "Noto Sans"
        fonts = run._element.rPr.rFonts
        fonts.set(qn("w:cs"), FONT)
        fonts.set(qn("w:eastAsia"), FONT)
        language = OxmlElement("w:lang")
        language.set(qn("w:bidi"), "ml-IN")
        run._element.rPr.append(language)
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()
