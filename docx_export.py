import io, re
from docx import Document
from docx.shared import Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

_LAT = re.compile(r"([A-Za-z0-9][A-Za-z0-9 ,'’.\-/%$]*[A-Za-z0-9]|[A-Za-z0-9])")
_BOLD = re.compile(r"(\[(?:unintelligible|inaudible|pause)? ?\d\d:\d\d:\d\d\])")
_LABEL = re.compile(r"^(\??[^\s:：]{1,30}(?: \d+)?[:：])\s*")


def _run(p, text, bold=False, rtl=False):
    r = p.add_run(text); r.bold = bold
    rp = r._r.get_or_add_rPr()
    if bold: rp.append(OxmlElement("w:bCs"))
    if rtl: rp.append(OxmlElement("w:rtl"))


def to_docx(text: str) -> bytes:
    d = Document()
    st = d.styles["Normal"]; st.font.name = "Arial"; st.font.size = Pt(13)
    rpr = st.element.get_or_add_rPr(); rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs"): rf.set(qn(a), "Arial")
    for line in [l.strip() for l in text.splitlines() if l.strip()]:
        p = d.add_paragraph(); p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT; p.paragraph_format.space_after = Pt(10)
        m = _LABEL.match(line)
        if m:
            _run(p, m.group(1), bold=True, rtl=True); _run(p, " ", rtl=True); line = line[m.end():]
        for part in _BOLD.split(line):
            if not part: continue
            if _BOLD.fullmatch(part): _run(p, part, bold=True); continue
            for sub in _LAT.split(part):
                if sub: _run(p, sub) if _LAT.fullmatch(sub) else _run(p, sub, rtl=True)
    buf = io.BytesIO(); d.save(buf); return buf.getvalue()
