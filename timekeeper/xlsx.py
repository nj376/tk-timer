"""Classeur .xlsx, bibliothèque standard uniquement (un .xlsx est un zip de XML).

Petit sous-ensemble d'openpyxl : polices, fonds, bordures, alignements, formats, cellules
fusionnées, volets figés, mise en page d'impression (A4, ajustement à la largeur, lignes
répétées, pied de page). Une formule porte aussi sa valeur calculée (aperçus, Quick Look) ;
Excel recalcule tout à l'ouverture.
"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class Font:
    size: float = 10
    bold: bool = False
    italic: bool = False
    color: str = "14171C"   # encre U-CIE
    name: str = "Arial"


@dataclass(frozen=True)
class Side:
    style: str            # thin, medium
    color: str


@dataclass(frozen=True)
class Border:
    top: Side | None = None
    bottom: Side | None = None


@dataclass(frozen=True)
class Align:
    horizontal: str | None = None
    vertical: str | None = None
    indent: int = 0
    wrap: bool = False


@dataclass
class Cell:
    value: object = None        # texte, nombre, date ; pour une formule : sa valeur calculée
    formula: str | None = None  # sans le « = »
    font: Font | None = None
    fill: str | None = None     # couleur de fond, « RRGGBB »
    border: Border | None = None
    fmt: str | None = None      # format de nombre
    align: Align | None = None


@dataclass
class Sheet:
    name: str
    cells: dict[tuple[int, int], Cell] = field(default_factory=dict)
    widths: dict[int, float] = field(default_factory=dict)    # colonne (1 = A) -> largeur
    heights: dict[int, float] = field(default_factory=dict)   # ligne -> hauteur
    merges: list[str] = field(default_factory=list)
    freeze: int = 0                   # lignes figées en haut
    landscape: bool = False
    print_rows: tuple[int, int] | None = None   # lignes répétées en haut de chaque page
    footer: str = ""                  # à gauche du pied de page ; « Page n / N » à droite

    def cell(self, row: int, col: int, value=None, formula: str | None = None, **style) -> Cell:
        c = self.cells.setdefault((row, col), Cell())
        if value is not None:
            c.value = value
        if formula is not None:
            c.formula = formula
        for k, v in style.items():
            setattr(c, k, v)
        return c


def col(i: int) -> str:
    """1 -> A, 27 -> AA."""
    s = ""
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
RNS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
CT = "application/vnd.openxmlformats-officedocument.spreadsheetml"


class Styles:
    """Polices, fonds, bordures et formats dédupliqués ; un index de style (xf) par combinaison."""

    def __init__(self):
        self.fonts = [Font(size=11, color="", name="Calibri")]   # police par défaut du classeur
        self.fills = [None, "gray125"]   # deux fonds imposés par le format
        self.borders = [Border()]
        self.fmts: list[str] = []
        self.xfs = [(0, 0, 0, 0, None)]

    @staticmethod
    def _index(items: list, item) -> int:
        if item not in items:
            items.append(item)
        return items.index(item)

    def xf(self, c: Cell) -> int:
        key = (self._index(self.fonts, c.font) if c.font else 0,
               self._index(self.fills, c.fill) if c.fill else 0,
               self._index(self.borders, c.border) if c.border else 0,
               164 + self._index(self.fmts, c.fmt) if c.fmt else 0,
               c.align)
        return self._index(self.xfs, key)

    def xml(self) -> str:
        def side(tag, s):
            return f'<{tag} style="{s.style}"><color rgb="FF{s.color}"/></{tag}>' if s else f"<{tag}/>"

        fmts = "".join(f'<numFmt numFmtId="{164 + i}" formatCode="{escape(f, {chr(34): "&quot;"})}"/>'
                       for i, f in enumerate(self.fmts))
        fonts = "".join(f'<font>{"<b/>" if f.bold else ""}{"<i/>" if f.italic else ""}<sz val="{f.size:g}"/>'
                        + (f'<color rgb="FF{f.color}"/>' if f.color else "") + f'<name val="{f.name}"/></font>' for f in self.fonts)
        fills = "".join(f'<fill><patternFill patternType="{p or "none"}"/></fill>' if p in (None, "gray125")
                        else f'<fill><patternFill patternType="solid"><fgColor rgb="FF{p}"/></patternFill></fill>'
                        for p in self.fills)
        borders = "".join(f"<border><left/><right/>{side('top', b.top)}{side('bottom', b.bottom)}<diagonal/></border>"
                          for b in self.borders)
        xfs = ""
        for font, fill, border, fmt, al in self.xfs:
            attrs = (f'numFmtId="{fmt}" fontId="{font}" fillId="{fill}" borderId="{border}" xfId="0"'
                     + (' applyNumberFormat="1"' if fmt else "") + (' applyFont="1"' if font else "")
                     + (' applyFill="1"' if fill else "") + (' applyBorder="1"' if border else ""))
            if al:
                a = "".join(f' {k}="{v}"' for k, v in (("horizontal", al.horizontal), ("vertical", al.vertical),
                                                       ("indent", al.indent or None),
                                                       ("wrapText", 1 if al.wrap else None)) if v)
                xfs += f'<xf {attrs} applyAlignment="1"><alignment{a}/></xf>'
            else:
                xfs += f"<xf {attrs}/>"
        return (HEAD + f"<styleSheet {NS}>"
                + (f'<numFmts count="{len(self.fmts)}">{fmts}</numFmts>' if self.fmts else "")
                + f'<fonts count="{len(self.fonts)}">{fonts}</fonts><fills count="{len(self.fills)}">{fills}</fills>'
                f'<borders count="{len(self.borders)}">{borders}</borders>'
                '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                f'<cellXfs count="{len(self.xfs)}">{xfs}</cellXfs>'
                '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def cell_xml(ref: str, c: Cell, s: int) -> str:
    st = f' s="{s}"' if s else ""
    v = c.value
    if isinstance(v, date):
        v = (v - date(1899, 12, 30)).days   # numéro de série Excel
    if c.formula is not None:
        f = f"<f>{escape(c.formula)}</f>"
        if isinstance(v, str):
            return f'<c r="{ref}"{st} t="str">{f}<v>{escape(v)}</v></c>'
        return f'<c r="{ref}"{st}>{f}' + (f"<v>{v}</v>" if v is not None else "") + "</c>"
    if v is None:
        return f'<c r="{ref}"{st}/>'
    if isinstance(v, (int, float)):
        return f'<c r="{ref}"{st}><v>{v}</v></c>'
    return f'<c r="{ref}"{st} t="inlineStr"><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'


def sheet_xml(sh: Sheet, styles: Styles) -> str:
    pane = (f'<pane ySplit="{sh.freeze}" topLeftCell="A{sh.freeze + 1}" activePane="bottomLeft" state="frozen"/>'
            if sh.freeze else "")
    cols = "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in sorted(sh.widths.items()))
    rows = ""
    for r in sorted({r for r, _ in sh.cells} | set(sh.heights)):
        ht = f' ht="{sh.heights[r]}" customHeight="1"' if r in sh.heights else ""
        cells = "".join(cell_xml(f"{col(c)}{r}", sh.cells[(r, c)], styles.xf(sh.cells[(r, c)]))
                        for c in sorted(c for rr, c in sh.cells if rr == r))
        rows += f'<row r="{r}"{ht}>{cells}</row>'
    merges = (f'<mergeCells count="{len(sh.merges)}">' + "".join(f'<mergeCell ref="{m}"/>' for m in sh.merges)
              + "</mergeCells>") if sh.merges else ""
    footer = ("&L&8" + sh.footer.replace("&", "&&") + "&R&8Page &P / &N") if sh.footer else ""
    return (HEAD + f'<worksheet {NS} {RNS}><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
            f'<sheetViews><sheetView showGridLines="0" workbookViewId="0">{pane}</sheetView></sheetViews>'
            f'<sheetFormatPr defaultRowHeight="15"/>' + (f"<cols>{cols}</cols>" if cols else "")
            + f"<sheetData>{rows}</sheetData>{merges}"
            '<pageMargins left="0.5" right="0.5" top="0.7" bottom="0.7" header="0.3" footer="0.3"/>'
            f'<pageSetup paperSize="9" orientation="{"landscape" if sh.landscape else "portrait"}" '
            'fitToWidth="1" fitToHeight="0"/>'
            + (f"<headerFooter><oddFooter>{escape(footer)}</oddFooter></headerFooter>" if footer else "")
            + "</worksheet>")


def write(path: Path, sheets: list[Sheet], title: str = "", creator: str = "") -> None:
    """Écrit le classeur (atomique). Dates du zip fixes : même contenu, même fichier."""
    styles = Styles()
    n = range(1, len(sheets) + 1)
    sheet_files = {f"xl/worksheets/sheet{i}.xml": sheet_xml(sh, styles) for i, sh in zip(n, sheets)}
    names = [sh.name[:31] for sh in sheets]
    defined = "".join(
        f'<definedName name="_xlnm.Print_Titles" localSheetId="{i}">'
        f"{escape(chr(39) + names[i] + chr(39))}!${sh.print_rows[0]}:${sh.print_rows[1]}</definedName>"
        for i, sh in enumerate(sheets) if sh.print_rows)
    files = {
        "[Content_Types].xml": HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/xl/workbook.xml" ContentType="{CT}.sheet.main+xml"/>'
        f'<Override PartName="/xl/styles.xml" ContentType="{CT}.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{CT}.worksheet+xml"/>' for i in n)
        + "</Types>",
        "_rels/.rels": HEAD + f"<Relationships {PKG_REL}>"
        f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        "</Relationships>",
        "docProps/core.xml": HEAD + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<dc:title>{escape(title)}</dc:title><dc:creator>{escape(creator)}</dc:creator></cp:coreProperties>",
        "xl/workbook.xml": HEAD + f"<workbook {NS} {RNS}><sheets>"
        + "".join(f'<sheet name="{escape(nm)}" sheetId="{i}" r:id="rId{i}"/>' for i, nm in zip(n, names))
        + "</sheets>" + (f"<definedNames>{defined}</definedNames>" if defined else "")
        + '<calcPr calcId="0" fullCalcOnLoad="1"/></workbook>',
        "xl/_rels/workbook.xml.rels": HEAD + f"<Relationships {PKG_REL}>"
        + "".join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in n)
        + f'<Relationship Id="rId{len(sheets) + 1}" Type="{REL}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": styles.xml(),   # après les onglets : les styles y sont collectés
        **sheet_files,
    }
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    tmp.replace(path)
