"""Render a PROSPERO draft from the supplied Markdown source."""

import argparse
from html import escape
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import shutil
from markdown_it import MarkdownIt
import fitz

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

DEFAULT_INPUT_MD = os.path.join(WORKSPACE_ROOT, "docs", "PROSPERO-draft-pmmr_crc_rt_ici.md")
DEFAULT_OUTPUT_PDF = os.path.join(WORKSPACE_ROOT, "projects", "pmmr_crc_rt_ici", "PROSPERO_pmmr_crc_rt_ici_draft.pdf")
DOCS_OUTPUT_PDF = os.path.join(WORKSPACE_ROOT, "docs", "PROSPERO_pmmr_crc_rt_ici_draft.pdf")


MATH = re.compile(r"\$(\\(?:ge|le)\s*[-+]?\d+(?:\.\d+)?(?:\\?%)?|\\(?:times|beta|alpha|kappa)|\\tau\^2|I\^2|BED_\{10\})\$")
SYMBOLS = {r"\times": "×", r"\beta": "β", r"\alpha": "α", r"\kappa": "κ",
           r"\tau^2": "τ²", "I^2": "I²", "BED_{10}": "BED₁₀"}


def clean_math_syntax(text: str) -> str:
    def convert(match):
        value = match[1]
        if value in SYMBOLS:
            return SYMBOLS[value]
        op = "≤" if value.startswith(r"\le") else "≥"
        return op + " " + value[3:].strip().replace(r"\%", "%")
    return MATH.sub(convert, text)


def build_prospero_html(md_content: str) -> str:
    md = MarkdownIt("default", {"html": False, "typographer": False, "linkify": False}).enable("table")

    def inline_math(state, silent):
        match = MATH.match(state.src, state.pos)
        if not match:
            return False
        if not silent:
            state.push("text", "", 0).content = clean_math_syntax(match[0])
        state.pos = match.end()
        return True

    md.inline.ruler.before("escape", "draft_math", inline_math)
    md.renderer.rules["image"] = lambda tokens, idx, options, env: escape(tokens[idx].content)
    standard_fence = md.renderer.rules["fence"]

    def render_fence(tokens, idx, options, env):
        token = tokens[idx]
        if token.info.strip().lower() in ("", "text"):
            text = escape(clean_math_syntax(token.content.strip()))
            return "<p>" + text.replace("\n", "<br>") + "</p>\n"
        return standard_fence(tokens, idx, options, env)

    md.renderer.rules["fence"] = render_fence
    tokens = md.parse(md_content)
    title = next((tokens[i + 1].content for i, tok in enumerate(tokens)
                  if tok.type == "heading_open" and tok.tag == "h1"), "PROSPERO registration draft")
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>{escape(title)}</title>
    <style>
    body {{font-family: sans-serif; color: #202d32; font-size: 10pt;}}
    h1, h2, h3 {{color: #184a54;}} h1 {{font-size: 19pt;}} h2 {{font-size: 15pt;}}
    table {{border-collapse: collapse;}} td, th {{padding: 4pt; border: 0.5pt solid #849b9f;}}
    </style></head><body>{md.renderer.render(tokens, md.options, {})}</body></html>"""


def compile_pdf(html_content: str, output_pdf_path: str) -> bool:
    """Publish a fresh PDF only after a local render and parse have succeeded."""
    target = Path(output_pdf_path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        page = fitz.paper_rect("a4")
        area = page + (42, 42, -42, -42)
        with TemporaryDirectory(dir=target.parent) as directory:
            candidate = Path(directory) / "draft.pdf"
            story = fitz.Story(html_content)
            with story.write_with_links(lambda *_: (page, area, None)) as document:
                document.save(str(candidate))
            with fitz.open(candidate) as document:
                if not len(document) or not any(p.get_text().strip() for p in document):
                    raise ValueError("The rendered PDF has no text")
            os.replace(candidate, target)
        return True
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"PDF compilation failed: {exc}", file=sys.stderr)
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path(DEFAULT_INPUT_MD))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    source = args.input.resolve()
    default_source = source == Path(DEFAULT_INPUT_MD).resolve()
    output = args.output or (Path(DEFAULT_OUTPUT_PDF) if default_source else source.with_suffix(".pdf"))
    if source == output.resolve():
        parser.error("Input and output must be different files")
    try:
        html = build_prospero_html(source.read_text(encoding="utf-8-sig"))
        if not compile_pdf(html, str(output)):
            return 1
        if default_source and output.resolve() == Path(DEFAULT_OUTPUT_PDF).resolve():
            mirror = Path(DOCS_OUTPUT_PDF)
            mirror.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=mirror.parent) as directory:
                copy = Path(directory) / "draft.pdf"
                shutil.copyfile(output, copy)
                os.replace(copy, mirror)
    except (OSError, ValueError) as exc:
        print(f"Cannot export draft: {exc}", file=sys.stderr)
        return 1
    print(f"PROSPERO draft PDF: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
