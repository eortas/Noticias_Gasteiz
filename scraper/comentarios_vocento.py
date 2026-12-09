"""Extracción de los comentarios de las noticias de los diarios de Vocento.

El HTML de la noticia solo nos sirve para localizar el identificador del hilo
(streamId) y el dominio. Los comentarios los pedimos después a la API pública
de Vocento, que devuelve los autores en un diccionario aparte y las respuestas
como comentarios planos enlazados por `parentCommentId`.
"""

import html as html_lib
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import requests

API_COMENTARIOS = "https://comments.vocento.com/api/v2/comment/list"

CABECERAS_NAVEGADOR = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36 Edg/158.0.0.0"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es,es-ES;q=0.9",
}

_RE_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"

# Buscamos primero los marcadores que Vocento deja en el HTML; el UUID del
# artículo se repite en varios scripts, así que lo usamos como red de seguridad.
_PATRONES_STREAM_ID = (
    rf"data-voc-comments-stream-id=[\"']({_RE_UUID})",
    rf"newsId[\"']?\s*[:=]\s*[\"']({_RE_UUID})",
    rf"articleId[\"']?\s*[:=]\s*[\"']({_RE_UUID})",
    rf"contentId[\"']?\s*[:=]\s*[\"']({_RE_UUID})",
)
_RE_ETIQUETAS = re.compile(r"<[^>]+>")


def extraer_stream_id(html_noticia: str) -> str:
    """Devuelve el UUID que identifica el hilo de comentarios de la noticia."""
    for patron in _PATRONES_STREAM_ID:
        coincidencia = re.search(patron, html_noticia, re.IGNORECASE)
        if coincidencia:
            return coincidencia.group(1).lower()

    # Si no aparece junto a una clave conocida, nos quedamos con el UUID más
    # repetido: el del artículo se cita en varios scripts y los de las metas no.
    candidatos = re.findall(_RE_UUID, html_noticia, re.IGNORECASE)
    if not candidatos:
        raise ValueError("No se encontró el streamId del artículo en el HTML.")
    return max(set(candidatos), key=candidatos.count).lower()


def _descargar_html(url_noticia: str) -> str:
    respuesta = requests.get(url_noticia, headers=CABECERAS_NAVEGADOR, timeout=15)
    respuesta.raise_for_status()
    return respuesta.text


def _consultar_pagina(
    dominio: str,
    stream_id: str,
    page: int,
    page_size: int,
    orden: str = "dateDesc",
) -> Dict[str, Any]:
    params = {
        "anonymous": "true",
        "domain": dominio,
        "streamId": stream_id,
        "page": page,
        "pageSize": page_size,
        "sort": orden,
    }
    cabeceras = {
        "User-Agent": CABECERAS_NAVEGADOR["User-Agent"],
        "Accept": "application/json",
        "Origin": f"https://{dominio}",
        "Referer": f"https://{dominio}/",
    }
    respuesta = requests.get(
        API_COMENTARIOS, params=params, headers=cabeceras, timeout=15
    )
    respuesta.raise_for_status()
    return respuesta.json()


def _limpiar_html(texto: str) -> str:
    """Quita etiquetas y espacios sobrantes conservando los acentos."""
    sin_etiquetas = _RE_ETIQUETAS.sub(" ", texto or "")
    return re.sub(r"\s+", " ", html_lib.unescape(sin_etiquetas)).strip()


def _texto_comentario(comentario: Dict[str, Any]) -> str:
    markdown = (comentario.get("markdown") or "").strip()
    if markdown:
        return markdown
    return _limpiar_html(comentario.get("html") or "")


def _nombre_autor(info_autor: Optional[Dict[str, Any]]) -> str:
    if not info_autor:
        return "Anónimo"
    # La API separa nombre y apellidos; el nick es el último recurso.
    partes = [info_autor.get("name") or "", info_autor.get("lastName") or ""]
    nombre = " ".join(parte.strip() for parte in partes if parte.strip())
    return nombre or info_autor.get("nickName") or "Anónimo"


def _normalizar_comentario(
    comentario: Dict[str, Any], autores: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    autor = autores.get(comentario.get("commenterId"), {})
    return {
        "id": comentario.get("commentId"),
        "padre": comentario.get("parentCommentId"),
        "autor": _nombre_autor(autor),
        "nick": autor.get("nickName") or "",
        "fecha": comentario.get("creationDate"),
        "texto": _texto_comentario(comentario),
        "votos_positivos": comentario.get("posVotes", 0),
        "votos_negativos": comentario.get("negVotes", 0),
        "puntuacion": comentario.get("score", 0),
        "respuestas": [],
    }


def _anidar_respuestas(comentarios: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Cuelga cada respuesta de su comentario padre y devuelve solo las raíces."""
    por_id = {comentario["id"]: comentario for comentario in comentarios}
    raices = []
    for comentario in comentarios:
        padre = por_id.get(comentario["padre"])
        if padre is not None:
            padre["respuestas"].append(comentario)
        else:
            raices.append(comentario)
    return raices


def obtener_comentarios_vocento(
    url_noticia: str,
    page: int = 1,
    page_size: int = 50,
    todas_las_paginas: bool = True,
    incluir_respuestas: bool = True,
) -> List[Dict[str, Any]]:
    """Descarga los comentarios aprobados de una noticia de Vocento.

    Si `todas_las_paginas` es True recorre el hilo completo; `page` y `page_size`
    solo se aplican a la primera petición. Con `incluir_respuestas` cada
    comentario raíz lleva su lista de respuestas en la clave "respuestas".
    """
    html_noticia = _descargar_html(url_noticia)
    stream_id = extraer_stream_id(html_noticia)
    dominio = urlparse(url_noticia).netloc

    crudos: List[Dict[str, Any]] = []
    autores: Dict[str, Dict[str, Any]] = {}
    total_aprobados: Optional[int] = None
    pagina_actual = page

    while True:
        datos = _consultar_pagina(dominio, stream_id, pagina_actual, page_size)
        autores.update(datos.get("commenters") or {})

        lote = datos.get("comments") or []
        crudos.extend(comentario for comentario in lote if not comentario.get("deleted"))

        if total_aprobados is None:
            total_aprobados = (datos.get("attributes") or {}).get("commentApproved")

        # Paramos al agotar el hilo: o llega un lote incompleto o ya hemos
        # reunido todos los comentarios aprobados que anuncia la API.
        if not todas_las_paginas or len(lote) < page_size:
            break
        if total_aprobados is not None and len(crudos) >= total_aprobados:
            break
        pagina_actual += 1

    comentarios = [_normalizar_comentario(comentario, autores) for comentario in crudos]
    return _anidar_respuestas(comentarios) if incluir_respuestas else comentarios


if __name__ == "__main__":
    import sys

    # Forzamos UTF-8 en consola para no perder tildes ni eñes al imprimir.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    url = (
        "https://www.elcorreo.com/alava/araba/"
        "condenado-vecino-vitoria-presionar-novia-tener-sexo-20261209184156-nt.html"
    )
    for comentario in obtener_comentarios_vocento(url):
        print(f"[{comentario['autor']}] ({comentario['fecha']}): {comentario['texto']}")
        for respuesta in comentario["respuestas"]:
            print(f"    └ [{respuesta['autor']}]: {respuesta['texto']}")
        print()
