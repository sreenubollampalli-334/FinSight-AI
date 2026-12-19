import re

from app.services.document_parser import ParsedDocument
from app.services.sec import FilingMetadata
from app.services.storage import sha256

TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def split_text(text: str, size: int, overlap: int) -> list[str]:
    tokens = list(TOKEN.finditer(text))
    chunks = []
    start = 0
    while start < len(tokens):
        end = min(start + size, len(tokens))
        chunks.append(text[tokens[start].start():tokens[end - 1].end()])
        if end == len(tokens):
            break
        start = end - overlap
    return chunks


def create_chunks(
    document: ParsedDocument, filing: FilingMetadata, ticker: str, size: int = 700, overlap: int = 100,
) -> list[dict]:
    if not 0 <= overlap < size:
        raise ValueError("Invalid chunk size or overlap")
    result = []
    pending = []
    section = None

    def emit(text: str, section_name: str, kind: str) -> None:
        prefix = ""
        if kind == "table" and len(TOKEN.findall(text)) > size:
            # Repeat a compact caption/first row in continuation chunks.
            first_row = text.splitlines()[0]
            prefix = split_text(first_row, max(1, min(size // 4, size - overlap - 1)), 0)[0] + "\n"
        budget = size - len(TOKEN.findall(prefix))
        for position, piece in enumerate(split_text(text, budget, min(overlap, budget - 1))):
            content = (prefix if position else "") + piece
            digest = sha256(content.encode("utf-8"))
            unique = f"{filing.accession_number}|{section_name}|{len(result)}|{digest}"
            result.append({
                "chunk_id": sha256(unique.encode("utf-8")),
                "ticker": ticker,
                "company_cik": filing.company_cik,
                "accession_number": filing.accession_number,
                "form_type": filing.form_type.value,
                "filing_date": filing.filing_date.isoformat(),
                "fiscal_year": document.fiscal_year if document.fiscal_year is not None else filing.fiscal_year,
                "period_end": filing.period_end.isoformat() if filing.period_end else None,
                "section": section_name,
                "kind": kind,
                "source_url": filing.source_url,
                "text": content,
                "content_hash": digest,
            })

    for block in document.blocks:
        if pending and (block.section != section or block.kind == "table"):
            emit("\n\n".join(pending), section, "text")
            pending.clear()
        section = block.section
        if block.kind == "table":
            emit(block.text, section, "table")
        else:
            pending.append(block.text)
    if pending:
        emit("\n\n".join(pending), section, "text")
    return result
