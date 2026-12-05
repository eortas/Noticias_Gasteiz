#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera el feed RSS 2.0 en castellano (es-ES) de Gasteiz Live a partir de
data/news.json.

Se ejecuta como paso del pipeline (run_pipeline.py) y escribe rss.xml en la
raíz del sitio, listo para suscribirse desde lectores de Android (Feedly,
Inoreader, NewsFlash, etc.).

Variables de entorno opcionales:
  SITE_URL   URL base del sitio (ej. https://gasteizlive.es).
             Por defecto https://gasteizlive.es

Solo usa la biblioteca estándar de Python.
"""
import json
import os
import html
from datetime import datetime, timezone
from email.utils import formatdate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEWS_FILE = os.path.join(ROOT, "data", "news.json")
RSS_FILE = os.path.join(ROOT, "rss.xml")
SITE_URL = os.environ.get("SITE_URL", "https://gasteizlive.vercel.app").rstrip("/")
FEED_TITLE = "Gasteiz Live – Noticias de Vitoria-Gasteiz (ES)"
FEED_DESCRIPTION = (
    "Últimas noticias de Vitoria-Gasteiz y Álava en castellano, "
    "analizadas por Inteligencia Artificial."
)
FEED_LANGUAGE = "es-ES"
MAX_ITEMS = 100  # mantén el feed ligero para lectores móviles


def rfc2822(date_str):
    """Convierte una fecha ISO 8601 a RFC 2822. Si no hay fecha, usa ahora."""
    if not date_str:
        return formatdate(timeval=None, localtime=False, usegmt=True)
    try:
        dt = datetime.fromisoformat(str(date_str))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return formatdate(timeval=dt.timestamp(), localtime=False, usegmt=True)
    except Exception:
        return formatdate(timeval=None, localtime=False, usegmt=True)


def sort_key(item):
    """Ordena por fecha descendente; las sin fecha van al final."""
    date_str = item.get("date")
    try:
        if date_str:
            return datetime.fromisoformat(str(date_str)).timestamp()
    except Exception:
        pass
    return 0


def enclosure_type(image_url):
    """Devuelve el MIME type aproximado de una imagen por su extensión."""
    if not image_url:
        return ""
    ext = os.path.splitext(image_url.split("?")[0])[1].lower()
    types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
    }
    return types.get(ext, "image/jpeg")


def is_real_image(image_url):
    """True si la imagen es una URL http(s) real (no una data-URI)."""
    return bool(image_url) and image_url.startswith(("http://", "https://"))


def build_rss(news):
    # Solo noticias reales en castellano, sin el resumen editorial (is_summary)
    # y solo las que tengan URL original para poder enlazarlas.
    items = [
        n for n in news
        if not n.get("is_summary") and n.get("url")
    ]
    items.sort(key=sort_key, reverse=True)
    items = items[:MAX_ITEMS]

    now_rfc = formatdate(timeval=None, localtime=False, usegmt=True)

    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append('<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">')
    lines.append("  <channel>")
    lines.append(f"    <atom:link href=\"{SITE_URL}/rss.xml\" rel=\"self\" type=\"application/rss+xml\" />")
    lines.append(f"    <title>{html.escape(FEED_TITLE, quote=True)}</title>")
    lines.append(f"    <link>{SITE_URL}</link>")
    lines.append(f"    <description>{html.escape(FEED_DESCRIPTION, quote=True)}</description>")
    lines.append(f"    <language>{FEED_LANGUAGE}</language>")
    lines.append(f"    <lastBuildDate>{now_rfc}</lastBuildDate>")
    lines.append("    <generator>Gasteiz Live</generator>")
    lines.append("    <ttl>60</ttl>")
    lines.append("    <image>")
    lines.append(f"      <url>{SITE_URL}/icon-512.png</url>")
    lines.append(f"      <title>{html.escape(FEED_TITLE, quote=True)}</title>")
    lines.append(f"      <link>{SITE_URL}</link>")
    lines.append("    </image>")

    for item in items:
        title = item.get("title") or "Noticia"
        body = item.get("body") or ""
        item_id = item.get("id") or ""
        # Enlace a la noticia reescrita en la web propia de Gasteiz Live, no al medio original
        link = f"{SITE_URL}/?id={item_id}" if item_id else SITE_URL
        guid = link
        pub_date = rfc2822(item.get("date"))
        source = item.get("source") or "Gasteiz Live"
        category = item.get("source_section") or item.get("category") or "Actualidad"
        image = item.get("image") or ""

        lines.append("    <item>")
        lines.append(f"      <title>{html.escape(title, quote=True)}</title>")
        lines.append(f"      <link>{html.escape(link, quote=True)}</link>")
        lines.append(f"      <guid isPermaLink=\"true\">{html.escape(guid, quote=True)}</guid>")
        lines.append(f"      <pubDate>{pub_date}</pubDate>")
        lines.append(f"      <author>{html.escape(source, quote=True)}</author>")
        lines.append(f"      <category>{html.escape(category, quote=True)}</category>")
        # Descripción en CDATA para conservar caracteres especiales del cuerpo.
        lines.append("      <description><![CDATA[" + body + "]]></description>")
        if is_real_image(image):
            enc_type = enclosure_type(image)
            lines.append(
                f"      <enclosure url=\"{html.escape(image, quote=True)}\" "
                f"length=\"0\" type=\"{enc_type}\" />"
            )
        lines.append("    </item>")

    lines.append("  </channel>")
    lines.append("</rss>")
    return "\n".join(lines) + "\n"


def main():
    with open(NEWS_FILE, "r", encoding="utf-8") as f:
        news = json.load(f)

    rss = build_rss(news)

    with open(RSS_FILE, "w", encoding="utf-8") as f:
        f.write(rss)

    print(f"[OK] RSS generado: {RSS_FILE} ({len(rss.splitlines())} líneas, "
          f"{sum(1 for n in news if not n.get('is_summary') and n.get('url'))} noticias incluidas)")


if __name__ == "__main__":
    main()
