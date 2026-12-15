"""Convierte una guía Markdown a PDF.

Uso:
    python -m scripts.generar_pdf_guia                         # guía por defecto
    python -m scripts.generar_pdf_guia docs/guia_uso_app.md    # otra

Salida: mismo nombre con extensión `.pdf` al lado del `.md`.
Depende de `markdown` y `xhtml2pdf` (instalados por `requirements.txt`).
"""
from __future__ import annotations

import sys
from pathlib import Path

import re

import markdown
from xhtml2pdf import pisa

# xhtml2pdf usa Helvetica base y no tiene glyphs para emojis ni algunos símbolos.
# Mapeamos los más usados a texto equivalente antes de renderizar.
REEMPLAZOS_UNICODE = {
    "✅": "",       # icono informativo; el contexto ya alcanza
    "🚀": "",
    "🔄": "",
    "⬇️": "",
    "⬇": "",
    "📊": "",
    "🏠": "",
    "📥": "",
    "🧪": "",
    "⚙️": "",
    "⚙": "",
    "📜": "",
    "🎯": "",
    "🎲": "",
    "🧩": "",
    "⏳": "",
    "🚧": "",
    "⭐": "(*)",
    "→": "->",
    "←": "<-",
    "↑": "^",
    "↓": "v",
    "–": "-",
    "—": "-",
    "“": '"', "”": '"',
    "‘": "'", "’": "'",
    "…": "...",
}

# Emojis del rango BMP superior que no soporta la fuente base
_EMOJI_RE = re.compile(
    r"[\U0001F000-\U0001FFFF]|[☀-➿]|[-]"
)


def _limpiar_para_pdf(texto: str) -> str:
    for k, v in REEMPLAZOS_UNICODE.items():
        texto = texto.replace(k, v)
    texto = _EMOJI_RE.sub("", texto)
    # Compactamos espacios dobles que puedan haber quedado
    texto = re.sub(r"[ \t]+\n", "\n", texto)
    return texto

CSS = """
@page {
    size: A4;
    margin: 2cm 1.8cm 2cm 1.8cm;
    @frame footer {
        -pdf-frame-content: pdf_footer;
        bottom: 1cm; left: 2cm; right: 2cm; height: 1cm;
    }
}
body {
    font-family: Helvetica, Arial, sans-serif;
    font-size: 10.5pt;
    line-height: 1.5;
    color: #222;
}
h1 { font-size: 20pt; color: #1a365d; margin-top: 0.5em; margin-bottom: 0.3em; }
h2 { font-size: 15pt; color: #1a365d; margin-top: 1.2em; margin-bottom: 0.4em;
     border-bottom: 1px solid #cbd5e0; padding-bottom: 3px; }
h3 { font-size: 12.5pt; color: #2b6cb0; margin-top: 1em; margin-bottom: 0.3em; }
p { margin: 0.5em 0; }
ul, ol { margin: 0.4em 0 0.4em 1.3em; }
li { margin: 0.2em 0; }
code {
    background: #f1f5f9; padding: 1px 4px; border-radius: 3px;
    font-family: "Courier New", Courier, monospace; font-size: 9.5pt;
}
pre {
    background: #f1f5f9; padding: 8px 10px; border-left: 3px solid #3182ce;
    border-radius: 3px; font-family: "Courier New", Courier, monospace;
    font-size: 9pt; white-space: pre-wrap; word-wrap: break-word;
    margin: 0.6em 0;
}
pre code { background: transparent; padding: 0; }
blockquote {
    border-left: 3px solid #cbd5e0; padding-left: 10px; margin: 0.6em 0;
    color: #4a5568; font-style: italic;
}
table {
    border-collapse: collapse; width: 100%; margin: 0.8em 0;
    font-size: 9.5pt;
}
th, td {
    border: 1px solid #cbd5e0; padding: 5px 8px; text-align: left;
    vertical-align: top;
}
th { background: #edf2f7; font-weight: bold; }
strong { color: #1a202c; }
hr { border: none; border-top: 1px solid #cbd5e0; margin: 1em 0; }
"""


def md_a_pdf(md_path: Path, pdf_path: Path | None = None) -> Path:
    if not md_path.exists():
        raise FileNotFoundError(md_path)
    pdf_path = pdf_path or md_path.with_suffix(".pdf")

    texto = md_path.read_text(encoding="utf-8")
    texto = _limpiar_para_pdf(texto)
    html_body = markdown.markdown(
        texto,
        extensions=["extra", "tables", "fenced_code", "sane_lists", "nl2br"],
    )

    titulo = md_path.stem.replace("_", " ").replace("-", " ").title()
    html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{titulo}</title>
<style>{CSS}</style></head>
<body>
<div id="pdf_footer"><font color="#888" size="7">PMC Web · {titulo}</font></div>
{html_body}
</body>
</html>"""

    with open(pdf_path, "wb") as f:
        result = pisa.CreatePDF(html, dest=f, encoding="utf-8")
    if result.err:
        raise RuntimeError(f"xhtml2pdf devolvió {result.err} errores")
    return pdf_path


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    args = sys.argv[1:]
    if not args:
        args = [str(root / "docs" / "guia_uso_app.md")]
    for ruta in args:
        md = Path(ruta)
        if not md.is_absolute():
            md = root / md
        pdf = md_a_pdf(md)
        print(f"OK: {pdf}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
