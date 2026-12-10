"""Plain text from an uploaded .txt / .md / .docx / .pdf (used by Job Match for resumes and job descriptions).

Nothing is stored. .docx is read with the standard library (it is a zip of XML); .pdf needs `pypdf`.
Scanned (image-only) PDFs have no text layer and are rejected with a clear message: we do not guess or run OCR.
"""
import base64
import binascii
import io
import re
import zipfile
from xml.etree import ElementTree as ET

MAX_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 30
MAX_XML_BYTES = 20 * 1024 * 1024
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class DocError(ValueError):
    """A problem the person can fix; the message is shown to them as written."""


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t ]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _docx(data: bytes) -> str:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        info = z.getinfo("word/document.xml")
    except (zipfile.BadZipFile, KeyError):
        raise DocError("This does not look like a valid .docx file. Save it again as .docx (not .doc) and retry.")
    if info.file_size > MAX_XML_BYTES:
        raise DocError("This Word file is too large to read.")
    root = ET.fromstring(z.read(info))
    lines = []
    for para in root.iter(W + "p"):
        parts = []
        for node in para.iter():
            if node.tag == W + "t" and node.text:
                parts.append(node.text)
            elif node.tag in (W + "tab",):
                parts.append(" ")
            elif node.tag in (W + "br", W + "cr"):
                parts.append("\n")
        lines.append("".join(parts))
    return "\n".join(lines)


def _pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
    except ImportError:
        raise DocError("PDF reading is not installed on the server yet. Run 'pip install pypdf' in the backend, or paste the text instead.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocError("This PDF is password-protected. Remove the password or paste the text instead.")
        pages = reader.pages[:MAX_PDF_PAGES]
        return "\n\n".join((p.extract_text() or "") for p in pages)
    except DocError:
        raise
    except (PdfReadError, ValueError, KeyError, OSError):
        raise DocError("This PDF could not be read. Try exporting it again, or paste the text instead.")


def extract(filename: str, data: bytes) -> dict:
    name = (filename or "").lower()
    if len(data) > MAX_BYTES:
        raise DocError("The file is larger than 5 MB.")
    if not data:
        raise DocError("The file is empty.")
    if name.endswith((".txt", ".md")):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
    elif name.endswith(".docx"):
        text = _docx(data)
    elif name.endswith(".pdf"):
        text = _pdf(data)
    elif name.endswith(".doc"):
        raise DocError("Old .doc files cannot be read. Save the document as .docx or PDF and upload that.")
    else:
        raise DocError("Upload a .txt, .pdf or .docx file, or paste the text.")
    text = _clean(text)
    if len(text) < 20:
        raise DocError("No readable text was found. A scanned or image-only file has no text; paste the text instead.")
    return {"text": text[:20000], "truncated": len(text) > 20000, "chars": min(len(text), 20000)}


def from_base64(filename: str, b64: str) -> dict:
    try:
        raw = base64.b64decode(b64, validate=False)
    except (binascii.Error, ValueError):
        raise DocError("The file could not be decoded.")
    return extract(filename, raw)
