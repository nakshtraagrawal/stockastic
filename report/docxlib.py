"""Small helpers on top of python-docx for the STOCKASTIC report."""
import re
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

FONT = "Times New Roman"
MONO = "Consolas"
BLUE = RGBColor(0x1F, 0x4E, 0x79)
HEAD_FILL = "DCE6F1"


def _set_rfonts(rpr, name):
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), name)


def style_font(style, name=FONT, size=None, bold=None, italic=None, color=None):
    style.font.name = name
    _set_rfonts(style.element.get_or_add_rPr(), name)
    if size:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if italic is not None:
        style.font.italic = italic
    if color is not None:
        style.font.color.rgb = color


def run_font(run, name):
    run.font.name = name
    _set_rfonts(run._element.get_or_add_rPr(), name)


class Report:
    def __init__(self):
        self.doc = Document()
        self.refs = {}          # key -> entry text
        self.ref_order = []     # keys in order of first citation
        self.fig_n = 0
        self.tab_n = 0
        self._setup()

    # ------------------------------------------------------------------ setup
    def _setup(self):
        d = self.doc
        sec = d.sections[0]
        sec.orientation = WD_ORIENT.PORTRAIT
        sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
        sec.left_margin, sec.right_margin = Inches(1.0), Inches(0.85)
        sec.top_margin, sec.bottom_margin = Inches(0.8), Inches(0.8)
        sec.header_distance = sec.footer_distance = Inches(0.4)

        st = d.styles
        normal = st["Normal"]
        style_font(normal, FONT, 12)
        pf = normal.paragraph_format
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf.line_spacing = 1.15
        pf.space_after = Pt(6)
        pf.space_before = Pt(0)
        for name, size, before, after in (("Heading 1", 16, 12, 8), ("Heading 2", 13, 10, 4), ("Heading 3", 12, 8, 4)):
            s = st[name]
            style_font(s, FONT, size, bold=True, italic=False, color=BLUE)
            s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            s.paragraph_format.space_before = Pt(before)
            s.paragraph_format.space_after = Pt(after)
            s.paragraph_format.keep_with_next = True
            s.paragraph_format.line_spacing = 1.0
        cap = st["Caption"]
        style_font(cap, FONT, 10, bold=True, italic=False, color=RGBColor(0, 0, 0))
        cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_before = Pt(4)
        cap.paragraph_format.space_after = Pt(8)
        lb = st["List Bullet"]
        style_font(lb, FONT, 12)
        lb.paragraph_format.space_after = Pt(3)
        lb.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        for n in ("TOC 1", "TOC 2", "TOC 3", "Table of Figures"):
            try:
                style_font(st[n], FONT, 11)
            except KeyError:
                pass
        # Front-matter heading that looks like Heading 1 but is not collected by the TOC
        try:
            fh = st["Front Heading"]
        except KeyError:
            from docx.enum.style import WD_STYLE_TYPE
            fh = st.add_style("Front Heading", WD_STYLE_TYPE.PARAGRAPH)
        fh.base_style = normal
        style_font(fh, FONT, 16, bold=True, color=BLUE)
        fh.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        fh.paragraph_format.space_before = Pt(12)
        fh.paragraph_format.space_after = Pt(8)
        fh.paragraph_format.keep_with_next = True

        # header and footer as in the template
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = hp.add_run("M.S. RAMAIAH INSTITUTE OF TECHNOLOGY  |  MSR NAGAR, BENGALURU – 560054")
        r.bold = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
        run_font(r, FONT)
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = fp.add_run("AI Course Project Report  |  Page ")
        r.font.size = Pt(9)
        run_font(r, FONT)
        self.field(fp, "PAGE", "1", size=9)

        # TOC and lists are static text (filled by static_list), so Word need not refresh fields on open

    # ------------------------------------------------------------------ fields / refs
    def field(self, par, instr, result="", size=None, bold=False):
        def mk(tag, **attrs):
            el = OxmlElement(tag)
            for k, v in attrs.items():
                el.set(qn(k), v)
            return el
        r1 = par.add_run()
        r1._element.append(mk("w:fldChar", **{"w:fldCharType": "begin", "w:dirty": "true"}))
        r2 = par.add_run()
        it = mk("w:instrText")
        it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        it.text = f" {instr} "
        r2._element.append(it)
        r3 = par.add_run()
        r3._element.append(mk("w:fldChar", **{"w:fldCharType": "separate"}))
        r4 = par.add_run(result)
        r5 = par.add_run()
        r5._element.append(mk("w:fldChar", **{"w:fldCharType": "end"}))
        for r in (r1, r2, r3, r4, r5):
            run_font(r, FONT)
            if size:
                r.font.size = Pt(size)
            if bold:
                r.bold = True
        return r4

    def define_refs(self, refs: dict):
        self.refs = refs

    def _cite(self, text):
        def rep(m):
            keys = [k.strip().lstrip("@") for k in m.group(1).split(";")]
            out = []
            for k in keys:
                if k not in self.refs:
                    raise KeyError(f"unknown reference {k}")
                if k not in self.ref_order:
                    self.ref_order.append(k)
                out.append(f"[{self.ref_order.index(k) + 1}]")
            return ", ".join(out)
        return re.sub(r"\[(@[\w-]+(?:\s*;\s*@[\w-]+)*)\]", rep, text)

    # ------------------------------------------------------------------ text
    def _runs(self, par, text, size=None, bold=False, italic=False, color=None):
        text = self._cite(text)
        for tok in re.split(r"(\*\*.+?\*\*|`[^`]+?`|(?<![\w*])\*[^*\s][^*]*?\*(?![\w*]))", text):
            if not tok:
                continue
            b, i, mono = bold, italic, False
            if tok.startswith("**") and tok.endswith("**"):
                tok, b = tok[2:-2], True
            elif tok.startswith("`") and tok.endswith("`"):
                tok, mono = tok[1:-1], True
            elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
                tok, i = tok[1:-1], True
            r = par.add_run(tok)
            r.bold, r.italic = b, i
            run_font(r, MONO if mono else FONT)
            if mono:
                r.font.size = Pt((size or 12) - 1.5)
            elif size:
                r.font.size = Pt(size)
            if color is not None:
                r.font.color.rgb = color
        return par

    def p(self, text="", align=None, size=None, bold=False, italic=False, after=None, before=None, style=None,
          keep=False, color=None):
        par = self.doc.add_paragraph(style=style)
        self._runs(par, text, size=size, bold=bold, italic=italic, color=color)
        if align == "center":
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == "left":
            par.alignment = WD_ALIGN_PARAGRAPH.LEFT
        elif align == "right":
            par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if after is not None:
            par.paragraph_format.space_after = Pt(after)
        if before is not None:
            par.paragraph_format.space_before = Pt(before)
        if keep:
            par.paragraph_format.keep_with_next = True
        return par

    def h1(self, text, new_page=True):
        par = self.doc.add_paragraph(self._cite(text), style="Heading 1")
        par.paragraph_format.page_break_before = new_page
        return par

    def h2(self, text):
        return self.doc.add_paragraph(self._cite(text), style="Heading 2")

    def h3(self, text):
        return self.doc.add_paragraph(self._cite(text), style="Heading 3")

    def front(self, text):
        return self.doc.add_paragraph(text, style="Front Heading")

    def bullets(self, items, size=None):
        for it in items:
            par = self.doc.add_paragraph(style="List Bullet")
            self._runs(par, it, size=size)

    def code(self, text, size=8):
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf = par.paragraph_format
        pf.line_spacing = 1.0
        pf.space_after = Pt(8)
        pf.left_indent = Inches(0.1)
        ppr = par._element.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F2F2F2")
        ppr.append(shd)
        lines = text.strip("\n").split("\n")
        for i, line in enumerate(lines):
            r = par.add_run(line)
            run_font(r, MONO)
            r.font.size = Pt(size)
            if i < len(lines) - 1:
                r.add_break()
        return par

    def page_break(self):
        par = self.doc.add_paragraph()
        par.paragraph_format.space_after = Pt(0)
        par.add_run().add_break(WD_BREAK.PAGE)

    # ------------------------------------------------------------------ captions, figures, tables
    def caption(self, kind, text):
        par = self.doc.add_paragraph(style="Caption")
        n = self.fig_n if kind == "Figure" else self.tab_n
        r = par.add_run(f"{kind} ")
        run_font(r, FONT)
        self.field(par, f"SEQ {kind} \\* ARABIC", str(n), size=10, bold=True)
        r = par.add_run(": ")
        run_font(r, FONT)
        self._runs(par, text, size=10, bold=True)
        if kind == "Table":
            par.paragraph_format.keep_with_next = True
        return par

    def figure(self, path, width_in, text):
        self.fig_n += 1
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.keep_with_next = True
        par.paragraph_format.space_after = Pt(2)
        par.add_run().add_picture(str(path), width=Inches(width_in))
        self.caption("Figure", text)
        return self.fig_n

    def next_fig(self):
        return self.fig_n + 1

    def next_tab(self):
        return self.tab_n + 1

    def table(self, headers, rows, widths, text=None, size=9.5, bold_first_col=False, align=None):
        if text is not None:
            self.tab_n += 1
            self.caption("Table", text)
        t = self.doc.add_table(rows=1, cols=len(headers))
        t.style = self.doc.styles["Table Grid"]
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        hdr = t.rows[0]
        trpr = hdr._tr.get_or_add_trPr()
        th = OxmlElement("w:tblHeader")
        th.set(qn("w:val"), "true")
        trpr.append(th)
        for i, h in enumerate(headers):
            self._cell(hdr.cells[i], h, size, bold=True, fill=HEAD_FILL)
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                self._cell(cells[i], str(v), size, bold=(bold_first_col and i == 0),
                           align=(align[i] if align else None))
        for row in t.rows:
            # keep rows from splitting across pages
            trpr = row._tr.get_or_add_trPr()
            cs = OxmlElement("w:cantSplit")
            cs.set(qn("w:val"), "true")
            trpr.append(cs)
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
        # column grid and fixed layout, so every renderer uses the intended widths
        grid = t._tbl.tblGrid
        for gc, w in zip(grid.findall(qn("w:gridCol")), widths):
            gc.set(qn("w:w"), str(int(w * 1440)))
        # (t.autofit = False above already sets <w:tblLayout w:type="fixed"/>)
        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(4)
        return t

    def _cell(self, cell, text, size, bold=False, fill=None, align=None):
        cell.text = ""
        par = cell.paragraphs[0]
        lines = text.split("\n")
        for j, line in enumerate(lines):
            if j:
                par = cell.add_paragraph()
            par.alignment = {"c": WD_ALIGN_PARAGRAPH.CENTER, "r": WD_ALIGN_PARAGRAPH.RIGHT}.get(align,
                                                                                                WD_ALIGN_PARAGRAPH.LEFT)
            par.paragraph_format.space_after = Pt(1)
            par.paragraph_format.line_spacing = 1.0
            self._runs(par, line, size=size, bold=bold)
        if fill:
            tcpr = cell._tc.get_or_add_tcPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:color"), "auto")
            shd.set(qn("w:fill"), fill)
            tcpr.append(shd)

    # ------------------------------------------------------------------ references
    def reference_list(self, anchor):
        """Insert the numbered list before `anchor` (an empty paragraph), then remove the anchor."""
        unused = [k for k in self.refs if k not in self.ref_order]
        if unused:
            raise ValueError(f"references never cited: {unused}")
        for i, k in enumerate(self.ref_order, 1):
            par = anchor.insert_paragraph_before()
            par.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf = par.paragraph_format
            pf.left_indent = Inches(0.45)
            pf.first_line_indent = Inches(-0.45)
            pf.space_after = Pt(4)
            pf.line_spacing = 1.0
            r = par.add_run(f"[{i}]\t")
            run_font(r, FONT)
            r.font.size = Pt(11)
            # reference text: no citation markup inside; *italic* allowed
            for tok in re.split(r"(\*[^*]+\*)", self.refs[k]):
                if not tok:
                    continue
                rr = par.add_run(tok[1:-1] if tok.startswith("*") else tok)
                rr.italic = tok.startswith("*")
                run_font(rr, FONT)
                rr.font.size = Pt(11)
            tabs = pf.tab_stops
            tabs.add_tab_stop(Inches(0.45))
        anchor._element.getparent().remove(anchor._element)

    # ------------------------------------------------------------------ static TOC / lists
    def collect_entries(self):
        """Headings (TOC) and captions (LOF, LOT) in document order, as (text, level)."""
        toc, lof, lot = [], [], []
        lv = {"Heading 1": 1, "Heading 2": 2, "Heading 3": 3}
        for par in self.doc.paragraphs:
            name, text = par.style.name, " ".join(par.text.split())
            if name in lv and text:
                toc.append([text, lv[name]])
            elif name == "Caption" and text.startswith("Figure "):
                lof.append([text, 1])
            elif name == "Caption" and text.startswith("Table "):
                lot.append([text, 1])
        return toc, lof, lot

    def static_list(self, marker, entries, pages):
        """Replace the marker paragraph with one line per entry: text, dot leader, page number."""
        from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
        width = self.doc.sections[0].page_width - self.doc.sections[0].left_margin - self.doc.sections[0].right_margin
        for text, level in entries:
            par = marker.insert_paragraph_before()
            pf = par.paragraph_format
            pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf.space_after = Pt(3 if level == 1 else 1)
            pf.space_before = Pt(4 if level == 1 and marker.text == "@@TOC@@" else 0)
            pf.left_indent = Inches(0.25 * (level - 1))
            pf.line_spacing = 1.0
            pf.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
            r = par.add_run(f"{text}\t{pages.get(text, '00')}")
            r.font.size = Pt(11)
            r.bold = (level == 1 and marker.text == "@@TOC@@")
            run_font(r, FONT)
        marker._p.getparent().remove(marker._p)

    def save(self, path):
        self.doc.save(str(path))
