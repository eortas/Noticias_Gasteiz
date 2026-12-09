import pytest

from api import comments as comments_api


def test_count_comments_includes_nested_replies():
    sample = [
        {
            "id": 1,
            "respuestas": [
                {"id": 2, "respuestas": []},
                {"id": 3, "respuestas": [{"id": 4, "respuestas": []}]},
            ],
        },
        {"id": 5, "respuestas": []},
    ]

    assert comments_api.count_comments(sample) == 5


def test_fetch_article_comments_rejects_invalid_url():
    with pytest.raises(ValueError, match="URL no válida"):
        comments_api.fetch_article_comments("not-a-url")


def test_fetch_article_comments_handles_unsupported_media(monkeypatch):
    def fake_obtener(_url):
        raise ValueError("No se encontró el streamId del artículo en el HTML.")

    monkeypatch.setattr(comments_api, "obtener_comentarios_vocento", fake_obtener)

    result = comments_api.fetch_article_comments("https://example.com/noticia")

    assert result["supported"] is False
    assert result["total"] == 0
    assert result["comments"] == []


def test_fetch_article_comments_returns_comments_and_total(monkeypatch):
    sample = [
        {
            "id": "c1",
            "autor": "Ana",
            "fecha": "2026-12-09T10:00:00Z",
            "texto": "Buen artículo",
            "votos_positivos": 3,
            "votos_negativos": 0,
            "respuestas": [
                {
                    "id": "c2",
                    "autor": "Luis",
                    "fecha": "2026-12-09T10:05:00Z",
                    "texto": "Totalmente de acuerdo",
                    "votos_positivos": 1,
                    "votos_negativos": 0,
                    "respuestas": [],
                }
            ],
        }
    ]

    monkeypatch.setattr(comments_api, "obtener_comentarios_vocento", lambda _url: sample)

    result = comments_api.fetch_article_comments("https://www.elcorreo.com/noticia.html")

    assert result == {
        "supported": True,
        "total": 2,
        "comments": sample,
    }
