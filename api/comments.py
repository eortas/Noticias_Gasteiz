from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import sys
import urllib.parse

# Añadimos scraper/ al path para importar comentarios_vocento sin cargar scraper/__init__.py.
SCRAPER_DIR = str(Path(__file__).resolve().parent.parent / "scraper")
if SCRAPER_DIR not in sys.path:
    sys.path.insert(0, SCRAPER_DIR)

from comentarios_vocento import obtener_comentarios_vocento


def count_comments(comments):
    """Contamos recursivamente todos los comentarios y sus respuestas anidadas."""
    total = 0
    for comment in comments:
        total += 1 + count_comments(comment.get("respuestas", []))
    return total


def fetch_article_comments(target_url):
    """Obtenemos los comentarios de la noticia y normalizamos la respuesta de la API."""
    parsed = urllib.parse.urlparse(target_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL no válida")

    try:
        comments = obtener_comentarios_vocento(target_url)
    except ValueError:
        return {
            "supported": False,
            "total": 0,
            "comments": [],
            "message": "Este medio no tiene comentarios compatibles disponibles.",
        }

    return {
        "supported": True,
        "total": count_comments(comments),
        "comments": comments,
    }


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status_code, payload):
        self.send_response(status_code)
        self.send_header("Content-type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        url_path = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url_path.query)
        target_url = query.get("url", [None])[0]

        if not target_url:
            self._send_json(400, {"error": "Falta el parámetro url"})
            return

        try:
            payload = fetch_article_comments(target_url)
            self._send_json(200, payload)
        except ValueError as err:
            self._send_json(400, {"error": str(err)})
        except Exception as err:
            self._send_json(500, {"error": str(err)})
        return
