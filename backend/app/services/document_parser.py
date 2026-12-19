from dataclasses import asdict, dataclass
import re
import warnings

from bs4 import BeautifulSoup, Comment, NavigableString, Tag, XMLParsedAsHTMLWarning

from app.core.exceptions import AppError


@dataclass
class DocumentBlock:
    section: str
    kind: str
    text: str


@dataclass
class ParsedDocument:
    fiscal_year: int | None
    blocks: list[DocumentBlock]

    def to_dict(self) -> dict:
        return asdict(self)


SECTION_PATTERNS = (
    (r"item\s+1a\b[.\s:-]*risk factors|^risk factors$", "Risk factors"),
    (r"item\s+1\b[.\s:-]*business|^business overview$|^business$", "Business overview"),
    (r"item\s+[27]\b[.\s:-]*management.s discussion|^management.s discussion and analysis", "Management discussion and analysis"),
    (r"item\s+[18]\b[.\s:-]*financial statements|^(consolidated )?financial statements$", "Financial statements"),
)


def clean(text: str) -> str:
    return " ".join(text.split())


def detect_section(text: str) -> str | None:
    if len(text) > 180:
        return None
    for pattern, label in SECTION_PATTERNS:
        if re.match(pattern, text, flags=re.IGNORECASE):
            return label
    if re.match(r"^item\s+\d+[a-z]?\b", text, re.IGNORECASE):
        return "General"
    return None


def table_text(table: Tag) -> str:
    lines = []
    caption = table.find("caption", recursive=False)
    if caption:
        lines.append(clean(caption.get_text(" ", strip=True)))
    for row in table.find_all("tr"):
        if row.find_parent("table") is not table:
            continue
        cells = [
            clean(cell.get_text(" ", strip=True))
            for cell in row.find_all(["td", "th"], recursive=False)
        ]
        if any(cells):
            lines.append(" | ".join(cells))
    return "\n".join(lines)


def parse_filing(html: bytes) -> ParsedDocument:
    # SEC inline XBRL filings often use XHTML. The HTML parser tolerates their markup.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(html, "lxml")
    fiscal_years = set()
    for node in soup.find_all(attrs={"name": re.compile(r"^(?:dei:)?DocumentFiscalYearFocus$", re.IGNORECASE)}):
        value = clean(node.get_text())
        if re.fullmatch(r"[0-9]{4}", value):
            fiscal_years.add(int(value))
    fiscal_year = next(iter(fiscal_years)) if len(fiscal_years) == 1 else None

    for node in soup.find_all(["script", "style", "head", "noscript", "ix:header", "ix:hidden"]):
        node.decompose()
    for node in soup.select("[hidden], [style]"):
        if node.attrs is not None and (node.has_attr("hidden") or re.search(
            r"display\s*:\s*none|visibility\s*:\s*hidden", node.get("style", ""), re.I
        )):
            node.decompose()
    blocks = []
    section = "General"
    pending = []

    def flush(kind: str = "paragraph") -> None:
        nonlocal section
        text = clean("".join(pending))
        pending.clear()
        if text:
            identified = detect_section(text)
            if identified:
                section = identified
                kind = "heading"
            blocks.append(DocumentBlock(section, kind, text))

    def visit(node) -> None:
        if isinstance(node, Comment):
            return
        if isinstance(node, NavigableString):
            pending.append(str(node))
        elif isinstance(node, Tag):
            if node.name == "table":
                flush()
                text = table_text(node)
                if text:
                    blocks.append(DocumentBlock(section, "table", text))
            elif node.name == "br":
                pending.append(" ")
            elif node.name in {"p", "div", "li", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6"}:
                flush()
                if node.name == "li":
                    pending.append("• ")
                for child in node.children:
                    visit(child)
                flush("heading" if node.name.startswith("h") else "list" if node.name == "li" else "paragraph")
            else:
                for child in node.children:
                    visit(child)

    visit(soup.body or soup)
    flush()
    if not blocks:
        raise AppError(422, "DOCUMENT_EMPTY", "No readable filing content was found")
    return ParsedDocument(fiscal_year, blocks)
