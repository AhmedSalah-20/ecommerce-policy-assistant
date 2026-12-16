"""Génère le rapport de projet (docs/rapport_projet_fr.docx).

Ce module contient la mise en forme ; lancer docs/report_content_fr.py.

Dépendances (hors requirements.txt) : python-docx, matplotlib.
Les champs (table des matières, listes, numéros de page) sont mis à jour par Word.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyBboxPatch
from docx import Document
from PIL import Image

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots"
OUT = ROOT / "docs" / "rapport_projet_fr.docx"
FIG = Path(tempfile.mkdtemp(prefix="rapport_fig_"))

# Informations de la page de garde.
ETABLISSEMENT = "TEK-UP"
ENCADRANT = "Nadjib Mohamed Mehdi Bendaoud"
ANNEE = "2026 – 2027"
AUTEURS = ["Ahmed Amine Salah", "Ahmed Fridhi", "Aziz Hichri"]

# Rapport en noir et blanc : noir partout, les gris ne servent qu’à distinguer les barres.
NAVY = TEAL = ORANGE = GREY = "#000000"
LIGHT = "#FFFFFF"
BAR_LIGHT, BAR_MID, BAR_DARK = "#BFBFBF", "#6E6E6E", "#000000"

# ------------------------------------------------------------------ figures


def _canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h), dpi=200)
    ax.set_xlim(0, w * 10)
    ax.set_ylim(0, h * 10)
    ax.axis("off")
    return fig, ax


def _save(fig, name):
    path = FIG / f"{name}.png"
    fig.savefig(path, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    return path


def box(ax, x, y, w, h, text, fill=LIGHT, edge=TEAL, color=NAVY, size=8.5, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2",
                                fc="white", ec="black", lw=1.1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, color="black",
            fontweight="bold" if bold else "normal", linespacing=1.35)


def arrow(ax, x1, y1, x2, y2, label="", dashed=False, size=7.5):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", color=GREY, lw=1.1, ls="--" if dashed else "-"))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.9, label, ha="center", va="bottom", fontsize=size, color=NAVY)


def fig_method():
    fig, ax = _canvas(7, 2.6)
    steps = [("Cadrage et\ndonnées", "phases 0-3"), ("Outils\nde base", "phases 4-7"),
             ("Assistant\ncomplet", "phases 8-12"), ("Expérience et\névaluation", "phases 13-15"),
             ("Livraison", "phases 16-17")]
    for i, (name, sub) in enumerate(steps):
        x = 1 + i * 14
        box(ax, x, 10, 11.5, 11, name, fill=TEAL if i == 2 else LIGHT, color="white" if i == 2 else NAVY, bold=True, size=8)
        ax.text(x + 5.75, 6.5, sub, ha="center", fontsize=8, color=GREY)
        if i < 4:
            arrow(ax, x + 11.6, 15.5, x + 13.9, 15.5)
    return _save(fig, "method")


def fig_usecase():
    fig, ax = _canvas(7, 4.2)

    def actor(x, y, name):
        ax.add_patch(Ellipse((x, y + 6), 2.6, 2.6, fc="white", ec=NAVY, lw=1.2))
        for xs, ys in (([x, x], [y + 4.7, y + 1]), ([x - 2.2, x + 2.2], [y + 3.4, y + 3.4]),
                       ([x, x - 2], [y + 1, y - 2.5]), ([x, x + 2], [y + 1, y - 2.5])):
            ax.plot(xs, ys, color=NAVY, lw=1.2)
        ax.text(x, y - 5, name, ha="center", fontsize=8.5, color=NAVY)

    actor(7, 22, "Utilisateur")
    actor(63, 22, "Service LLM\n(Gemini)")
    ax.add_patch(plt.Rectangle((17, 2), 36, 38, fc="none", ec=GREY, lw=1))
    ax.text(35, 37.5, "Assistant de données et de politiques", ha="center", fontsize=9, fontweight="bold", color=NAVY)
    cases = ["Poser une question\nsur les données", "Poser une question\nsur les politiques",
             "Poser une question\ncombinée", "Consulter le SQL\net les sources", "Consulter le schéma\net l’état du service"]
    for i, c in enumerate(cases):
        y = 31.5 - i * 6.6
        ax.add_patch(Ellipse((35, y), 22, 5.6, fc=LIGHT, ec=TEAL, lw=1.1))
        ax.text(35, y, c, ha="center", va="center", fontsize=7.5, color=NAVY)
        ax.plot([10, 24], [25, y], color=GREY, lw=0.8)
        if i < 3:
            ax.plot([46, 59], [y, 25], color=GREY, lw=0.8, ls="--")
    return _save(fig, "usecase")


def fig_architecture():
    fig, ax = _canvas(7, 4.6)
    ax.text(1, 44, "Présentation", fontsize=8, color=GREY)
    box(ax, 18, 40, 34, 5, "Interface Streamlit")
    ax.text(1, 35, "API", fontsize=8, color=GREY)
    box(ax, 18, 31, 34, 5, "API FastAPI  (/chat, /health, /schema, /policies)")
    ax.text(1, 25, "Orchestration", fontsize=8, color=GREY)
    box(ax, 18, 21, 34, 6, "Workflow LangGraph\nfiltre, routage, SQL, recherche, réponse", fill=TEAL, color="white", bold=True)
    box(ax, 55, 26, 14, 5.5, "Routeur\nTF-IDF", edge=ORANGE)
    box(ax, 55, 18, 14, 5.5, "LLM Gemini\n2.5 Flash", edge=ORANGE)
    ax.text(1, 15, "Outils", fontsize=8, color=GREY)
    box(ax, 18, 11, 34, 5.5, "Serveur MCP (stdio)\nrun_sql · search_policies · explain_schema", fill=NAVY, color="white", bold=True)
    ax.text(1, 4, "Données", fontsize=8, color=GREY)
    box(ax, 13, 0.5, 20, 6, "Base SQLite Olist\n(lecture seule)")
    box(ax, 37, 0.5, 20, 6, "6 politiques, 51 sections\n+ vecteurs")
    for a in ((35, 40, 35, 36.2), (35, 31, 35, 27.2), (35, 21, 35, 16.7)):
        arrow(ax, *a)
    arrow(ax, 52.2, 25, 54.8, 28)
    arrow(ax, 52.2, 23, 54.8, 21)
    arrow(ax, 27, 11, 23, 6.7)
    arrow(ax, 43, 11, 47, 6.7)
    return _save(fig, "architecture")


def fig_workflow():
    fig, ax = _canvas(7, 5.4)
    box(ax, 28, 48, 14, 4.5, "guard (filtre)", bold=True)
    box(ax, 52, 48, 16, 4.5, "Refus (lecture seule)", edge=ORANGE)
    box(ax, 28, 40, 14, 4.5, "route", bold=True)
    box(ax, 5, 32, 14, 4.5, "split (question\ncombinée)")
    box(ax, 17, 24, 16, 4.5, "sql_generate")
    box(ax, 17, 16, 16, 4.5, "sql_execute")
    box(ax, 1, 16, 12, 4.5, "sql_repair\n(2 fois max.)", edge=ORANGE)
    box(ax, 45, 16, 16, 4.5, "policy_search")
    box(ax, 28, 6, 16, 4.5, "compose (réponse)", fill=TEAL, color="white", bold=True)
    box(ax, 31, 0, 10, 3.6, "Fin", fill=NAVY, color="white")
    arrow(ax, 35, 48, 35, 44.7)
    arrow(ax, 42.2, 50.2, 51.8, 50.2, "écriture")
    arrow(ax, 28, 41, 12, 36.7, "both")
    arrow(ax, 33, 40, 26, 28.7, "sql")
    arrow(ax, 40, 40, 53, 20.7, "policy")
    arrow(ax, 12, 32, 20, 28.7)
    arrow(ax, 25, 24, 25, 20.7)
    arrow(ax, 17, 19.2, 13.2, 19.2, "erreur")
    arrow(ax, 7, 20.7, 17, 25.5)
    arrow(ax, 33.2, 18.2, 44.8, 18.2, "si both")
    arrow(ax, 26, 16, 33, 10.7)
    arrow(ax, 52, 16, 40, 10.7)
    arrow(ax, 36, 6, 36, 3.8)
    return _save(fig, "workflow")


def fig_sequence():
    fig, ax = _canvas(7.2, 5.2)
    actors = ["Utilisateur", "Interface", "API", "Workflow", "LLM", "Serveur MCP"]
    xs = [5 + i * 12.4 for i in range(6)]
    for x, a in zip(xs, actors):
        box(ax, x - 5, 47, 10, 4, a, bold=True, size=7.5)
        ax.plot([x, x], [1, 47], color=GREY, lw=0.7, ls=":")
    msgs = [(0, 1, "question"), (1, 2, "POST /chat"), (2, 3, "answer()"), (3, 3, "filtre + routage : both"),
            (3, 4, "découper la question"), (3, 4, "générer le SQL"), (3, 5, "run_sql"), (5, 3, "lignes"),
            (3, 5, "search_policies"), (5, 3, "sections + scores"), (3, 4, "composer la réponse"),
            (4, 3, "réponse + sources"), (3, 2, "résultat + trace"), (2, 1, "JSON"), (1, 0, "affichage")]
    y = 44
    for a, b, label in msgs:
        if a == b:
            ax.text(xs[a] + 0.8, y, "↻ " + label, fontsize=7, color=TEAL, va="center")
        else:
            arrow(ax, xs[a], y, xs[b], y, dashed=b < a)
            ax.text((xs[a] + xs[b]) / 2, y + 0.4, label, ha="center", va="bottom", fontsize=7, color=NAVY)
        y -= 2.85
    return _save(fig, "sequence")


def fig_er():
    fig, ax = _canvas(7.2, 4.8)

    def entity(x, y, name, cols):
        h = 3.4 + len(cols) * 2.1
        ax.add_patch(plt.Rectangle((x, y - h), 19, h, fc="white", ec=NAVY, lw=1))
        ax.add_patch(plt.Rectangle((x, y - 3.2), 19, 3.2, fc="white", ec=NAVY, lw=1))
        ax.text(x + 9.5, y - 1.6, name, ha="center", va="center", fontsize=7.5, color="black", fontweight="bold")
        for i, c in enumerate(cols):
            ax.text(x + 0.8, y - 4.6 - i * 2.1, c, va="center", fontsize=6.5, color=NAVY)

    entity(1, 47, "customers", ["customer_id (PK)", "customer_unique_id", "customer_city", "customer_state"])
    entity(26, 47, "orders", ["order_id (PK)", "customer_id (FK)", "order_status", "order_purchase_timestamp",
                              "order_delivered_customer_date", "order_estimated_delivery_date"])
    entity(52, 47, "order_payments", ["order_id (PK, FK)", "payment_sequential (PK)", "payment_type",
                                      "payment_installments", "payment_value"])
    entity(1, 28, "order_reviews", ["review_id (PK)", "order_id (PK, FK)", "review_score", "review_comment_message"])
    entity(26, 26, "order_items", ["order_id (PK, FK)", "order_item_id (PK)", "product_id (FK)", "seller_id (FK)",
                                   "price", "freight_value"])
    entity(52, 28, "products", ["product_id (PK)", "product_category_name (FK)", "product_weight_g"])
    entity(1, 10, "sellers", ["seller_id (PK)", "seller_state"])
    entity(52, 10, "category_translation", ["product_category_name (PK)", "…_name_english"])
    for x1, y1, x2, y2, l in ((20, 42, 26, 42, "1..N"), (45, 42, 52, 42, "1..N"), (35.5, 31, 35.5, 26, ""),
                              (26, 33, 20, 25, "1..N"), (45, 18, 52, 23, "N..1"), (26, 14, 20, 7, "N..1"),
                              (61.5, 18.3, 61.5, 10, "N..1")):
        ax.plot([x1, x2], [y1, y2], color=GREY, lw=1.1)
        if l:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.6, l, ha="center", fontsize=6.5, color=NAVY)
    return _save(fig, "er")


def fig_bars(name, labels, series, ylabel, ylim=None, fmt="{:.2f}", size=(6.6, 3.2)):
    fig, ax = plt.subplots(figsize=size, dpi=200)
    n = len(series)
    width = 0.8 / n
    for i, (label, values, color) in enumerate(series):
        pos = [j - 0.4 + width * (i + 0.5) for j in range(len(labels))]
        bars = ax.bar(pos, values, width * 0.95, label=label, color=color)
        ax.bar_label(bars, labels=[fmt.format(v).replace(".", ",") for v in values], fontsize=7, padding=1)
    ax.set_xticks(range(len(labels)), labels, fontsize=8)
    ax.set_ylabel(ylabel, fontsize=8)
    ax.tick_params(axis="y", labelsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    if ylim:
        ax.set_ylim(*ylim)
    if n > 1:
        ax.legend(fontsize=7.5, frameon=False, ncol=n, loc="upper center", bbox_to_anchor=(0.5, 1.13))
    return _save(fig, name)


# ------------------------------------------------------------------ helpers Word

doc = Document()


def shade(cell, hex_color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hex_color.lstrip("#"))
    tc_pr.append(shd)


def field(paragraph, instr, placeholder=" "):
    def char(kind):
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
        return el

    run = paragraph.add_run()
    run._r.append(char("begin"))
    text = OxmlElement("w:instrText")
    text.set(qn("xml:space"), "preserve")
    text.text = instr
    run._r.append(text)
    run._r.append(char("separate"))
    value = OxmlElement("w:t")
    value.text = placeholder
    run._r.append(value)
    run._r.append(char("end"))


def rich(paragraph, text):
    """**gras** et `code` dans un paragraphe."""
    import re

    for part in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
        if part.startswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(10)
        elif part:
            paragraph.add_run(part)


def P(*texts):
    for t in texts:
        rich(doc.add_paragraph(), t)


def B(*items, numbered=False):
    for t in items:
        rich(doc.add_paragraph(style="List Number" if numbered else "List Bullet"), t)


def H1(text, new_page=False):
    h = doc.add_heading(text, level=1)
    h.paragraph_format.page_break_before = new_page
    if not new_page:
        h.paragraph_format.space_before = Pt(24)


def H2(text):
    doc.add_heading(text, level=2)


def H3(text):
    doc.add_heading(text, level=3)


def front_title(text, new_page=True):
    p = doc.add_paragraph(style="Front Title")
    p.paragraph_format.page_break_before = new_page
    p.paragraph_format.keep_with_next = True
    if not new_page:
        p.paragraph_format.space_before = Pt(24)
    p.add_run(text)


def caption(kind, text):
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(f"{kind} ")
    field(p, f"SEQ {kind} \\* ARABIC", "1")
    p.add_run(f" : {text}")
    return p


def T(headers, rows, title, widths=None):
    cap = caption("Tableau", title)
    cap.paragraph_format.keep_with_next = True
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = table.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h)
        r.bold = True
    for n, row in enumerate(rows):
        cells = table.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            rich(cells[i].paragraphs[0], str(v))
    for ri, row in enumerate(table.rows):
        tr_pr = row._tr.get_or_add_trPr()
        no_split = OxmlElement("w:cantSplit")
        tr_pr.append(no_split)
        if ri == 0:
            header = OxmlElement("w:tblHeader")
            tr_pr.append(header)
        for i, c in enumerate(row.cells):
            if widths:
                c.width = Cm(widths[i])
            for p in c.paragraphs:
                p.style = doc.styles["Table Text"]
                if ri == 0:
                    p.paragraph_format.keep_with_next = True
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def F(path, title, width=16):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    if Path(path).parent == SHOTS:
        gray = FIG / Path(path).name
        Image.open(path).convert("L").save(gray)
        path = gray
    p.add_run().add_picture(str(path), width=Cm(width * 0.82))
    caption("Figure", title)


def code(text, title=None):
    if title:
        p = doc.add_paragraph()
        p.add_run(title).italic = True
        p.paragraph_format.keep_with_next = True
    table = doc.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    cell = table.rows[0].cells[0]
    cell.text = ""
    p = cell.paragraphs[0]
    p.style = doc.styles["Code"]
    p.add_run(text)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def setup_styles():
    s = doc.styles
    normal = s["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11.5)
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.25
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "fr-FR")
    normal.element.get_or_add_rPr().append(lang)
    for name, size, color, before, after in (("Heading 1", 22, NAVY, 0, 22), ("Heading 2", 15, NAVY, 16, 8),
                                             ("Heading 3", 12.5, TEAL, 10, 6)):
        st = s[name]
        st.font.name = "Cambria"
        rfonts = st.element.rPr.find(qn("w:rFonts"))
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rfonts.attrib.pop(qn(attr), None)
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color.lstrip("#"))
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    from docx.enum.style import WD_STYLE_TYPE

    for name in ("Front Title", "Table Text", "Code"):
        s.add_style(name, WD_STYLE_TYPE.PARAGRAPH).base_style = normal
    ft = s["Front Title"]
    ft.font.name, ft.font.size, ft.font.bold = "Cambria", Pt(22), True
    ft.font.color.rgb = RGBColor(0, 0, 0)
    ft.paragraph_format.space_after = Pt(22)
    tt = s["Table Text"]
    tt.font.size = Pt(9.5)
    tt.paragraph_format.space_after = Pt(0)
    tt.paragraph_format.line_spacing = 1.1
    tt.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cd = s["Code"]
    cd.font.name, cd.font.size = "Consolas", Pt(8.5)
    cd.paragraph_format.space_after = Pt(0)
    cd.paragraph_format.line_spacing = 1.0
    cd.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cap = s["Caption"]
    cap.font.size, cap.font.italic, cap.font.bold = Pt(9.5), True, False
    cap.font.color.rgb = RGBColor(0, 0, 0)


def cover():
    def line(text, size, bold=False, color=NAVY, before=0, after=4, font="Calibri"):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        r = p.add_run(text)
        r.font.size, r.bold, r.font.name = Pt(size), bold, font
        r.font.color.rgb = RGBColor.from_string(color.lstrip("#"))

    line(ETABLISSEMENT, 22, True)
    line("RAPPORT DE PROJET", 14, True, TEAL, before=70, after=16)
    line("Assistant de données et de politiques e-commerce", 28, True, font="Cambria", after=14)
    line("Conception et réalisation d’un assistant en langage naturel combinant\n"
         "Text-to-SQL, recherche documentaire, protocole MCP et fine-tuning", 13, color=NAVY, after=60)
    line("Réalisé par", 12, color=GREY, after=6)
    for a in AUTEURS:
        line(a, 15, True)
    line("Encadré par", 12, color=GREY, before=40, after=6)
    line(ENCADRANT, 14, True)
    line(f"Année universitaire {ANNEE}", 12, color=GREY, before=80)


def page_setup():
    section = doc.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21)
    section.left_margin = section.right_margin = Cm(2.3)
    section.top_margin = section.bottom_margin = Cm(2.2)
    section.different_first_page_header_footer = True
    header = section.header.paragraphs[0]
    header.text = "Assistant de données et de politiques e-commerce"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header.runs[0].font.size = Pt(9)
    header.runs[0].font.color.rgb = RGBColor(0, 0, 0)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field(footer, "PAGE", "1")
