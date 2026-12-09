from api.extract import clean_paragraph_text, extract_paragraphs_from_html


def test_clean_paragraph_removes_leading_ellipsis_and_fixes_spacing():
    raw = "...El Ayuntamiento aprob&oacute; la medida ayer.Hoy entra en vigor,aunque costar&aacute; 3.5 millones a las 17:45 ."

    cleaned = clean_paragraph_text(raw)

    assert cleaned == (
        "El Ayuntamiento aprobó la medida ayer. Hoy entra en vigor, aunque costará 3.5 millones a las 17:45."
    )


def test_clean_paragraph_handles_unicode_ellipsis_and_inline_tags():
    raw = "… <strong>Vitoria</strong> suma un nuevo servicio.<br>La medida es oficial."

    cleaned = clean_paragraph_text(raw)

    assert cleaned == "Vitoria suma un nuevo servicio. La medida es oficial."


def test_extract_paragraphs_from_jsonld_cleans_leading_ellipsis_and_splits_sentences():
    html = """
    <html><head>
    <script type="application/ld+json">
    {
        "articleBody": "... Primera frase de prueba en Vitoria.Segunda frase sin espacio.Tercera frase completa.Cuarta frase final del bloque."
    }
    </script>
    </head><body></body></html>
    """

    paragraphs = extract_paragraphs_from_html(html)

    assert paragraphs == [
        "Primera frase de prueba en Vitoria. Segunda frase sin espacio. Tercera frase completa.",
        "Cuarta frase final del bloque.",
    ]


def test_extract_paragraphs_from_html_supports_vdp_and_preserves_tag_spaces():
    html = """
    <html><body>
        <p class="v-d-p">… El alcalde de <strong>Vitoria-Gasteiz</strong> presentó el plan de movilidad sostenible en la ciudad.</p>
        <p class="v-d-p">Suscríbete para seguir leyendo este artículo exclusivo.</p>
    </body></html>
    """

    paragraphs = extract_paragraphs_from_html(html)

    assert paragraphs == [
        "El alcalde de Vitoria-Gasteiz presentó el plan de movilidad sostenible en la ciudad."
    ]
