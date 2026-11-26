import argparse
import os
import shutil
import tempfile
import re
import sys
from pathlib import Path
import docx
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

SENTINEL = "\uE000LITERAL_STAR\uE000"
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+?)\*(?!\*)")
SUB_RE = re.compile(r"(?<![A-Za-z0-9])(Δ?T)([csa])(?![A-Za-z0-9])|([₁₂])")
UNICODE_SUB_MAP = {"₁": "1", "₂": "2"}
CORR_STAR_RE = re.compile(r"([¹²³⁴⁵⁶⁷⁸⁹†‡])\*")


def emit_text_with_subscripts(paragraph, text: str, bold: bool, italic: bool, size_pt: int) -> None:
    """Append runs to a Word paragraph, rendering Tc/Ts/Ta/ΔTc/ΔTs and ₁/₂ as native Word subscript runs."""
    pos = 0
    for m in SUB_RE.finditer(text):
        if m.start() > pos:
            r = paragraph.add_run(text[pos:m.start()])
            r.bold = bold
            r.italic = italic
            r.font.name = "Times New Roman"
            r.font.size = Pt(size_pt)
        if m.group(1) is not None:
            r_base = paragraph.add_run(m.group(1))
            r_base.bold = bold
            r_base.italic = italic
            r_base.font.name = "Times New Roman"
            r_base.font.size = Pt(size_pt)

            r_sub = paragraph.add_run(m.group(2))
            r_sub.bold = bold
            r_sub.italic = italic
            r_sub.font.name = "Times New Roman"
            r_sub.font.size = Pt(size_pt)
            r_sub.font.subscript = True
        else:
            r_sub = paragraph.add_run(UNICODE_SUB_MAP[m.group(3)])
            r_sub.bold = bold
            r_sub.italic = italic
            r_sub.font.name = "Times New Roman"
            r_sub.font.size = Pt(size_pt)
            r_sub.font.subscript = True
        pos = m.end()
    if pos < len(text):
        r = paragraph.add_run(text[pos:])
        r.bold = bold
        r.italic = italic
        r.font.name = "Times New Roman"
        r.font.size = Pt(size_pt)


def parse_inline_and_add_runs(paragraph, raw_text: str, size_pt: int, force_bold: bool = False) -> None:
    """Two-stage bold + italic markdown tokenizer protecting literal asterisks such as ¹*."""
    protected = raw_text.replace(r"\*", SENTINEL)
    protected = CORR_STAR_RE.sub(lambda m: m.group(1) + SENTINEL, protected)

    b_pos = 0
    bold_chunks = []
    for bm in BOLD_RE.finditer(protected):
        if bm.start() > b_pos:
            bold_chunks.append((protected[b_pos:bm.start()], False))
        bold_chunks.append((bm.group(1), True))
        b_pos = bm.end()
    if b_pos < len(protected):
        bold_chunks.append((protected[b_pos:], False))

    for chunk_text, is_bold in bold_chunks:
        i_pos = 0
        for im in ITALIC_RE.finditer(chunk_text):
            if im.start() > i_pos:
                txt = chunk_text[i_pos:im.start()].replace(SENTINEL, "*")
                emit_text_with_subscripts(paragraph, txt, force_bold or is_bold, False, size_pt)
            txt_i = im.group(1).replace(SENTINEL, "*")
            emit_text_with_subscripts(paragraph, txt_i, force_bold or is_bold, True, size_pt)
            i_pos = im.end()
        if i_pos < len(chunk_text):
            txt = chunk_text[i_pos:].replace(SENTINEL, "*")
            emit_text_with_subscripts(paragraph, txt, force_bold or is_bold, False, size_pt)


def source_lines(path: Path) -> list[str]:
    text = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8-sig"), flags=re.S)
    return [line.strip() for line in text.splitlines() if line.strip()]


def cells(line: str) -> list[str]:
    return [cell.strip().replace(r"\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip("|"))]


def is_table(lines: list[str], pos: int) -> bool:
    return (pos + 1 < len(lines) and lines[pos].startswith("|") and lines[pos + 1].startswith("|")
            and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells(lines[pos + 1])))


def create_document_from_md(md_path: Path) -> tuple[docx.Document, list[str]]:
    lines = source_lines(md_path)
    doc = docx.Document()
    sec = doc.sections[0]
    sec.top_margin = Inches(1.0)
    sec.bottom_margin = Inches(1.0)
    sec.left_margin = Inches(1.0)
    sec.right_margin = Inches(1.0)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(12)

    in_body = False
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if is_table(lines, idx):
            columns = cells(line)
            if len(cells(lines[idx + 1])) != len(columns):
                raise ValueError("Table header and divider have different widths")
            table = doc.add_table(rows=0, cols=len(columns))
            table.style = "Table Grid"
            rows = [columns]
            idx += 2
            while idx < len(lines) and lines[idx].startswith("|") and not is_table(lines, idx):
                rows.append(cells(lines[idx]))
                idx += 1
            for number, values in enumerate(rows):
                if len(values) != len(columns):
                    raise ValueError("Table row width differs from its header")
                for cell, value in zip(table.add_row().cells, values):
                    parse_inline_and_add_runs(cell.paragraphs[0], value, 12, force_bold=number == 0)
            continue
        idx += 1
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.5

        if line.startswith("# "):
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf.space_before = Pt(0)
            pf.space_after = Pt(10)
            parse_inline_and_add_runs(p, line[2:].strip(), size_pt=14, force_bold=True)
        elif line.startswith("## "):
            in_body = True
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf.space_before = Pt(12)
            pf.space_after = Pt(6)
            parse_inline_and_add_runs(p, line[3:].strip(), size_pt=12, force_bold=True)
        elif line.startswith("### "):
            in_body = True
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf.space_before = Pt(8)
            pf.space_after = Pt(4)
            parse_inline_and_add_runs(p, line[4:].strip(), size_pt=12, force_bold=True)
        elif not in_body:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf.space_before = Pt(0)
            pf.space_after = Pt(4 if idx < len(lines) else 6)
            parse_inline_and_add_runs(p, line, size_pt=12, force_bold=False)
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf.space_before = Pt(0)
            pf.space_after = Pt(6)
            parse_inline_and_add_runs(p, line, size_pt=12, force_bold=False)
    return doc, lines


def verify_compilation(
    md_path: Path,
    docx_paths: list[Path],
    expected_blocks: int,
    intro_expected: int,
    meth_expected: int,
    require_corr_star: str,
    allow_subheadings: bool,
) -> None:
    md_lines = source_lines(md_path)
    has_subheadings = any(ln.startswith("###") for ln in md_lines)

    intro_idx = next((i for i, ln in enumerate(md_lines) if ln.startswith("## ") and "Introduction" in ln), None)
    meth_idx = next((i for i, ln in enumerate(md_lines) if ln.startswith("## ") and "Materials and methods" in ln), None)
    next_after_meth = None
    if meth_idx is not None:
        next_after_meth = next((i for i in range(meth_idx + 1, len(md_lines)) if md_lines[i].startswith("## ")), len(md_lines))

    intro_paras = md_lines[intro_idx + 1 : meth_idx] if (intro_idx is not None and meth_idx is not None) else []
    meth_paras = md_lines[meth_idx + 1 : next_after_meth] if meth_idx is not None else []
    body_lines = [ln for ln in (intro_paras + meth_paras) if not ln.startswith("###")]
    has_lists = any(ln.startswith(("-", "* ", "1.", "2.", "3.")) for ln in body_lines)

    print(f"Structure: blocks={len(md_lines)}, intro={len(intro_paras)}, meth={len(meth_paras)}, subheadings={has_subheadings}, lists={has_lists}")
    if intro_expected > 0:
        if len(intro_paras) != intro_expected:
            raise ValueError(f"Expected {intro_expected} intro paras, got {len(intro_paras)}")
    if meth_expected > 0:
        if len(meth_paras) != meth_expected:
            raise ValueError(f"Expected {meth_expected} meth paras, got {len(meth_paras)}")
    if not allow_subheadings:
        if has_subheadings:
            raise ValueError("Unexpected ### micro-subheading found (run with --allow-subheadings only for final layout).")
    if has_lists:
        raise ValueError("Bullet or numbered list found inside manuscript body prose.")

    for dp in docx_paths:
        doc = docx.Document(str(dp))
        paras = [p.text for p in doc.paragraphs]
        cell_paras = [p for table in doc.tables for row in table.rows for cell in row.cells for p in cell.paragraphs]
        full_text = "\n".join(paras + [p.text for p in cell_paras])
        sub_runs = [r.text for p in [*doc.paragraphs, *cell_paras] for r in p.runs if r.font.subscript]
        has_double_star = "**" in full_text
        has_leaked_star = any("*" in CORR_STAR_RE.sub("", pt) for pt in paras[2:])
        corr_ok = (require_corr_star in full_text) if require_corr_star else True

        print(
            f"DOCX verified: {dp.name} | paras={len(paras)} | size={dp.stat().st_size} B | "
            f"has_double_star={has_double_star} | leaked_star={has_leaked_star} | "
            f"corr_star={corr_ok} | sub_runs={len(sub_runs)} {sorted(set(sub_runs))}"
        )
        if len(paras) != expected_blocks:
            raise ValueError(f"Expected {expected_blocks} Word paragraphs, got {len(paras)}")
        if has_double_star:
            raise ValueError(f"Leaked '**' found in {dp.name}")
        if has_leaked_star:
            raise ValueError(f"Leaked '*' found in {dp.name}")
        if not corr_ok:
            raise ValueError(f"Required marker '{require_corr_star}' missing in {dp.name}")
        if SUB_RE.search("\n".join(md_lines)):
            if not sub_runs:
                raise ValueError(f"Expected native Word subscript XML runs in {dp.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile Shubail scientific Markdown manuscript to journal-ready Word .docx.")
    parser.add_argument("--input", required=True, help="Path to source Markdown file.")
    parser.add_argument("--output", required=True, help="Path to primary output .docx file.")
    parser.add_argument("--mirror", default="", help="Optional secondary mirror .docx path (skips cleanly if locked by Word).")
    parser.add_argument("--intro-paras", type=int, default=4, help="Expected Introduction paragraph count (0 to skip check).")
    parser.add_argument("--meth-paras", type=int, default=4, help="Expected Methods paragraph count (0 to skip check).")
    parser.add_argument("--require-corr-star", default="", help="Exact string to verify preserved corresponding-author asterisk (e.g. '¹*').")
    parser.add_argument("--allow-subheadings", action="store_true", help="Allow ### subheadings for final journal submission layout.")
    args = parser.parse_args()

    md_path = Path(args.input)
    primary_path = Path(args.output)
    mirror = Path(args.mirror) if args.mirror else None
    outputs = [primary_path] + ([mirror] if mirror else [])
    if any(p.suffix.lower() != ".docx" or p.resolve() == md_path.resolve() for p in outputs):
        parser.error("Expected distinct Markdown source and .docx outputs")
    if len({p.resolve() for p in outputs}) != len(outputs):
        parser.error("Primary and mirror must be distinct")
    primary_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=primary_path.parent) as temp:
        snapshot = Path(temp) / "source.md"
        snapshot.write_bytes(md_path.read_bytes())
        candidate = Path(temp) / "verified.docx"
        doc, _ = create_document_from_md(snapshot)
        doc.save(str(candidate))
        verify_compilation(snapshot, [candidate], len(doc.paragraphs), args.intro_paras,
                           args.meth_paras, args.require_corr_star, args.allow_subheadings)
        if snapshot.read_bytes() != md_path.read_bytes():
            raise ValueError("Source manuscript changed during compilation")
        os.replace(candidate, primary_path)
        print(f"Saved: {primary_path}")
        if mirror:
            mirror.parent.mkdir(parents=True, exist_ok=True)
            try:
                with tempfile.TemporaryDirectory(dir=mirror.parent) as secondary:
                    copy = Path(secondary) / "verified.docx"
                    shutil.copyfile(primary_path, copy)
                    os.replace(copy, mirror)
            except PermissionError:
                print(f"SKIPPED (locked by Word): {mirror}")
    print("ALL VERIFICATION CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print(f"Compilation failed: {exc}", file=sys.stderr)
        sys.exit(1)
