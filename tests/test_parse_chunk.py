from ingest.chunk import chunk_article
from ingest.parse import parse_html

HTML = """
<html><body>
<p class="oj-normal">Considerando 1 ...</p>
<p class="oj-ti-section-1">CAPÍTULO I</p>
<p class="oj-ti-section-2">DISPOSICIONES GENERALES</p>
<p class="oj-ti-art">Artículo 1</p>
<p class="oj-sti-art">Objeto</p>
<p class="oj-normal">1. El presente Reglamento tiene por objeto mejorar el mercado.</p>
<p class="oj-normal">2. Se fijan:</p>
<table><tr><td><p class="oj-normal">a)</p></td><td><p class="oj-normal">normas armonizadas;</p></td></tr>
<tr><td><p class="oj-normal">b)</p></td><td><p class="oj-normal">prohibiciones.</p></td></tr></table>
<p class="oj-note">(1) Nota al pie que debe ignorarse.</p>
<p class="oj-ti-section-1">CAPÍTULO II</p>
<p class="oj-ti-section-2">PRÁCTICAS PROHIBIDAS</p>
<p class="oj-ti-art">Artículo 2</p>
<p class="oj-sti-art">Ámbito</p>
<p class="oj-normal">Texto del artículo dos.</p>
<p class="oj-normal">Hecho en Bruselas, el 13 de junio de 2024.</p>
<p class="oj-normal">Firma que no debe entrar en el artículo 2.</p>
<p class="oj-doc-ti">ANEXO I</p>
<p class="oj-normal">Contenido de anexo.</p>
</body></html>
"""


def test_parse_articles():
    arts = [a for a in parse_html(HTML, "ai-act") if a.kind == "articulo"]
    assert [a.number for a in arts] == ["1", "2"]
    a1, a2 = arts
    assert a1.title == "Objeto"
    assert a1.chapter == "CAPÍTULO I — DISPOSICIONES GENERALES"
    assert "a) normas armonizadas;" in a1.lines
    assert "b) prohibiciones." in a1.lines
    assert "Nota al pie" not in a1.text
    assert a2.chapter == "CAPÍTULO II — PRÁCTICAS PROHIBIDAS"
    assert a2.text == "Texto del artículo dos."  # la firma no entra en el último artículo


def test_chunk_short_article_is_single_chunk():
    art = parse_html(HTML, "ai-act")[0]
    chunks = chunk_article(art, max_chars=1800)
    assert len(chunks) == 1
    assert chunks[0].id == "ai-act-art1-0"
    assert chunks[0].header == "AI Act, Artículo 1 — Objeto"


def test_chunk_long_article_splits_and_keeps_metadata():
    art = parse_html(HTML, "rgpd")[0]
    art.lines = [f"{i}. " + ("palabra " * 60).strip() + "." for i in range(1, 8)]
    chunks = chunk_article(art, max_chars=500)
    assert len(chunks) > 1
    assert all(len(c.text) <= 500 for c in chunks)
    assert all(c.article == "1" and c.regulation_name == "RGPD" for c in chunks)
    assert [c.part for c in chunks] == list(range(len(chunks)))


ANNEX_HTML = """
<html><body>
<p class="oj-ti-art">Artículo 6</p>
<p class="oj-sti-art">Clasificación</p>
<p class="oj-normal">Texto del artículo seis.</p>
<p class="oj-normal">Hecho en Bruselas, el 13 de junio de 2024.</p>
<p class="oj-doc-ti">ANEXO III</p>
<p class="oj-doc-ti">Sistemas de IA de alto riesgo</p>
<p class="oj-ti-grseq-1">Sección A — Lista</p>
<p class="oj-normal">Intro del anexo.</p>
<table><tr><td></td><td><p class="oj-normal">1.</p></td>
<td><span>Directiva 2006/42/CE (<a href="x">DO L 157</a>)</span></td></tr></table>
<table><tr><td></td><td><p class="oj-normal">2.</p></td>
<td><span>Directiva 2009/48/CE</span></td></tr></table>
<p class="oj-doc-ti">ANEXO IV</p>
<p class="oj-doc-ti">Documentación técnica</p>
<p class="oj-normal">Texto del anexo cuatro.</p>
</body></html>
"""


def test_parse_annexes_with_title_sections_and_span_cells():
    arts = parse_html(ANNEX_HTML, "ai-act")
    assert [(a.kind, a.number) for a in arts] == [
        ("articulo", "6"),
        ("anexo", "III"),
        ("anexo", "IV"),
    ]
    a3, a4 = arts[1], arts[2]
    assert a3.title == "Sistemas de IA de alto riesgo"
    assert a3.lines[0] == "Sección A — Lista"
    # El texto de cada apartado está en un <span> y debe unirse a su número
    assert a3.lines[2].startswith("1. Directiva 2006/42/CE")
    assert a3.lines[3] == "2. Directiva 2009/48/CE"
    assert a4.title == "Documentación técnica"
    assert a4.text == "Texto del anexo cuatro."
    assert "Hecho en" not in arts[0].text


def test_annex_chunk_label_id_and_header():
    annex = parse_html(ANNEX_HTML, "ai-act")[1]
    chunk = chunk_article(annex, max_chars=1800)[0]
    assert chunk.kind == "anexo"
    assert chunk.id == "ai-act-anexoIII-0"
    assert chunk.label == "AI Act, Anexo III"
    assert chunk.header == "AI Act, Anexo III — Sistemas de IA de alto riesgo"
    article = chunk_article(parse_html(ANNEX_HTML, "ai-act")[0], max_chars=1800)[0]
    assert article.label == "AI Act, Artículo 6"
