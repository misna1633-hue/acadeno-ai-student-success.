"""Tiny dependency-free PDF writer for tabular reports (Helvetica, landscape A4, auto-paginated). Latin-1 text only."""
from typing import List, Sequence

W, H, M = 842, 595, 36  # landscape A4 in points
LINE = 13


def _esc(s: str) -> str:
    s = str(s).encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _fit(s, width_chars):
    s = "" if s is None else str(s)
    return s if len(s) <= width_chars else s[: max(0, width_chars - 1)] + "…".encode("latin-1", "replace").decode("latin-1")


def table_pdf(title: str, subtitle: str, headers: Sequence[str], rows: List[Sequence], footer: str = "") -> bytes:
    usable = W - 2 * M
    n = max(1, len(headers))
    col_w = usable / n
    chars = max(4, int(col_w / 5.2))
    per_page = int((H - 2 * M - 70) / LINE)
    pages = [rows[i:i + per_page] for i in range(0, max(1, len(rows)), per_page)] or [[]]
    objs: List[bytes] = []

    def add(b: bytes) -> int:
        objs.append(b)
        return len(objs)

    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    page_ids = []
    pages_obj_index = len(objs) + 1 + 2 * len(pages)  # reserved: Pages object comes after the page/content objects
    for pi, chunk in enumerate(pages):
        cmds = [f"BT /F2 15 Tf {M} {H - M - 10} Td ({_esc(title)}) Tj ET",
                f"BT /F1 9 Tf {M} {H - M - 26} Td ({_esc(subtitle)}) Tj ET"]
        y = H - M - 52
        for ci, h in enumerate(headers):
            cmds.append(f"BT /F2 8.5 Tf {M + ci * col_w} {y} Td ({_esc(_fit(h, chars))}) Tj ET")
        cmds.append(f"{M} {y - 4} m {W - M} {y - 4} l 0.5 w S")
        y -= LINE + 2
        for r in chunk:
            for ci, v in enumerate(r):
                cmds.append(f"BT /F1 8.5 Tf {M + ci * col_w} {y} Td ({_esc(_fit(v, chars))}) Tj ET")
            y -= LINE
        cmds.append(f"BT /F1 8 Tf {M} {M - 12} Td ({_esc(footer)}   Page {pi + 1} of {len(pages)}) Tj ET")
        stream = "\n".join(cmds).encode("latin-1", "replace")
        cid = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        pid = add(f"<< /Type /Page /Parent {pages_obj_index} 0 R /MediaBox [0 0 {W} {H}] /Contents {cid} 0 R "
                  f"/Resources << /Font << /F1 {font} 0 R /F2 {bold} 0 R >> >> >>".encode())
        page_ids.append(pid)
    pages_id = add(("<< /Type /Pages /Kids [" + " ".join(f"{p} 0 R" for p in page_ids) + f"] /Count {len(page_ids)} >>").encode())
    assert pages_id == pages_obj_index
    cat = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root {cat} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
