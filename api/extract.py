from http.server import BaseHTTPRequestHandler
import urllib.request
import urllib.parse
import json
import re
import html as html_module

from bs4 import BeautifulSoup


IMAGE_ATTRIBUTES = [
    'data-src', 'data-original', 'data-full-url', 'data-url',
    'data-actualsrc', 'data-lazy-src', 'src'
]

AUTHOR_PATTERNS = [
    r'(^|[\W_])authors?([\W_]|$)',
    r'(^|[\W_])autor(?:a|es|as)?([\W_]|$)',
    r'(^|[\W_])byline([\W_]|$)',
    r'(^|[\W_])firma([\W_]|$)',
    r'(^|[\W_])perfil([\W_]|$)',
    r'(^|[\W_])profile([\W_]|$)',
    r'(^|[\W_])avatar([\W_]|$)',
    r'(^|[\W_])journalists?([\W_]|$)',
    r'(^|[\W_])redactor(?:a|es|as)?([\W_]|$)',
    r'(^|[\W_])writer([\W_]|$)',
]


def get_image_url(tag):
    """Obtenemos la URL real aunque la web use carga diferida."""
    for attribute in IMAGE_ATTRIBUTES:
        value = tag.get(attribute)
        if value and not value.startswith('data:image'):
            return value.strip()

    for attribute in ['data-srcset', 'srcset']:
        value = tag.get(attribute)
        if value:
            candidates = [item.strip().split()[0] for item in value.split(',') if item.strip()]
            if candidates:
                return candidates[-1]

    return None


def is_author_image(img, image_url):
    """Detectamos retratos incluidos en bloques de autor o firma."""
    values = [image_url, img.get('alt', ''), img.get('title', '')]

    for element in [img, *list(img.parents)[:4]]:
        values.extend(element.get('class', []))
        values.append(element.get('id', ''))
        values.append(element.get('itemprop', ''))

    image_data = ' '.join(str(value) for value in values if value).lower()
    return any(re.search(pattern, image_data) for pattern in AUTHOR_PATTERNS)


def extract_images(html, target_url):
    """Extraemos las imágenes del artículo y convertimos sus rutas en absolutas."""
    soup = BeautifulSoup(html, 'html.parser')
    article_node = (
        soup.find('article')
        or soup.find('main')
        or soup.find('div', class_=lambda value: value and any(
            word in ' '.join(value if isinstance(value, list) else [value]).lower()
            for word in ['article', 'content', 'post', 'cuerpo', 'detail']
        ))
        or soup.body
        or soup
    )

    images = []
    seen = set()

    for picture in article_node.find_all('picture'):
        img = picture.find('img')
        image_url = None
        for source in picture.find_all('source'):
            image_url = get_image_url(source)
            if image_url:
                break
        if image_url and img:
            img['data-reader-src'] = image_url

    for img in article_node.find_all('img'):
        image_url = img.get('data-reader-src') or get_image_url(img)
        if not image_url:
            continue

        absolute_url = urllib.parse.urljoin(target_url, image_url)
        parsed_url = urllib.parse.urlparse(absolute_url)
        width = str(img.get('width', '')).replace('px', '')
        height = str(img.get('height', '')).replace('px', '')
        small_image = width.isdigit() and height.isdigit() and int(width) < 100 and int(height) < 100
        unwanted = any(word in absolute_url.lower() for word in ['logo', 'icon', 'pixel', 'tracking'])
        author_image = is_author_image(img, absolute_url)

        if parsed_url.scheme not in ['http', 'https'] or small_image or unwanted or author_image or absolute_url in seen:
            continue

        seen.add(absolute_url)
        images.append({
            'url': absolute_url,
            'alt': img.get('alt', '').strip()
        })

    if not images:
        meta_image = soup.find('meta', property='og:image')
        if meta_image and meta_image.get('content'):
            absolute_url = urllib.parse.urljoin(target_url, meta_image['content'])
            if urllib.parse.urlparse(absolute_url).scheme in ['http', 'https']:
                images.append({'url': absolute_url, 'alt': ''})

    return images[:12]

JUNK_PATTERNS = [
    r'Noticia relacionada.*?No\s*No',
    r'Noticia relacionada.*',
]

TEXT_BLACKLIST = [
    "©", "todos los derechos reservados", "vídeo es exclusivo",
    "disfruta de acceso", "inicia sesión", "temas", "comentarios",
    "suscríbete", "iniciar sesión", "lo más leído", "te puede interesar",
    "esta funcionalidad es exclusiva", "reporta un error", "whatsapp",
    "facebook",
]


def clean_paragraph_text(raw_text):
    """Normalizamos entidades HTML, puntos suspensivos iniciales y espacios tras puntuación."""
    if not raw_text:
        return ""

    text = re.sub(r'<[^>]+>', ' ', str(raw_text))
    text = html_module.unescape(text)
    text = re.sub(r'\s+', ' ', text).strip()

    for junk in JUNK_PATTERNS:
        text = re.sub(junk, '', text, flags=re.IGNORECASE).strip()

    # Eliminamos puntos suspensivos iniciales heredados de cortes del muro de pago.
    text = re.sub(r'^\s*(?:\.{2,}|…)+\s*', '', text)

    # Eliminamos puntos suspensivos intercalados ante palabra en minúscula ("Así ... lo estima").
    text = re.sub(r'\s+(?:\.{3}|…)\s+(?=[a-záéíóúüñ])', ' ', text)

    # Corregimos espacios sobrantes antes de signos de puntuación tras limpiar etiquetas.
    text = re.sub(r'\s+([.,;:!?])', r'\1', text)

    # Añadimos espacio tras punto, exclamación o interrogación cuando falta ante mayúscula o comilla.
    text = re.sub(r'(?<=[a-záéíóúüñ0-9][.!?])(?=[A-ZÁÉÍÓÚÜÑ¿¡«"“])', ' ', text)

    # Añadimos espacio tras coma, punto y coma o dos puntos cuando unen dos palabras.
    text = re.sub(r'(?<=[a-záéíóúüñ][,;:])(?=[A-Za-záéíóúüñÁÉÍÓÚÜÑ])', ' ', text)

    return re.sub(r'\s+', ' ', text).strip()


def format_article_paragraphs(raw_paragraphs):
    """Limpiamos y agrupamos los párrafos extraídos en bloques legibles."""
    final_paragraphs = []

    for raw_paragraph in raw_paragraphs:
        cleaned = clean_paragraph_text(raw_paragraph)
        if not cleaned or len(cleaned) <= 30:
            continue

        sentences = re.split(r'(?<=[.!?])\s+', cleaned)
        chunk = []
        for sentence in sentences:
            sentence = sentence.strip()
            if sentence:
                chunk.append(sentence)
            if len(chunk) >= 3:
                final_paragraphs.append(' '.join(chunk))
                chunk = []
        if chunk:
            final_paragraphs.append(' '.join(chunk))

    return final_paragraphs


def _extract_paragraphs_from_nodes(nodes):
    """Extraemos párrafos válidos a partir de una lista de nodos BeautifulSoup."""
    extracted = []
    seen = set()
    for node in nodes:
        text = clean_paragraph_text(node.get_text(" ", strip=True))
        lower = text.lower()
        if len(text) <= 40 or any(item in lower for item in TEXT_BLACKLIST):
            continue
        if not re.search(r'[.!?…»"]$', text) and len(text.split()) < 20:
            continue
        if lower in seen:
            continue
        seen.add(lower)
        extracted.append(text)
    return extracted


def extract_paragraphs_from_html(html):
    """Extraemos los párrafos del artículo priorizando párrafos reales sobre JSON-LD."""
    soup = BeautifulSoup(html, 'html.parser')

    # Priorizamos párrafos reales de Vocento (v-d-p / voc-p) para evitar cajas incrustadas del JSON-LD.
    for selector in ('p.v-d-p', 'p[class*="voc-p"], div[class*="voc-p"]'):
        vocento_paragraphs = _extract_paragraphs_from_nodes(soup.select(selector))
        if len(vocento_paragraphs) >= 2:
            return format_article_paragraphs(vocento_paragraphs)

    paragraphs = []
    ld_jsons = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)
    for ld in ld_jsons:
        try:
            data = json.loads(ld)
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict) and isinstance(item.get('articleBody'), str):
                    paragraphs.extend(item['articleBody'].split('\n'))
        except Exception:
            pass

    if not paragraphs:
        paragraphs = _extract_paragraphs_from_nodes(soup.find_all('p'))

    return format_article_paragraphs(paragraphs)


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url_path = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url_path.query)
        target_url = query.get('url', [None])[0]

        if not target_url:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'Falta el parametro URL')
            return
        try:
            is_elpais = 'elpais.com' in target_url.lower()
            
            headers_chrome = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
                'Accept-Language': 'es-ES,es;q=0.9,en;q=0.8'
            }
            
            headers_googlebot = {
                'User-Agent': 'Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8'
            }
            
            # El Pais blocks Googlebot User-Agent with 403 unless verified.
            # We prefer Chrome headers directly for El Pais to avoid latency.
            if is_elpais:
                primary_headers, fallback_headers = headers_chrome, headers_googlebot
            else:
                primary_headers, fallback_headers = headers_googlebot, headers_chrome

            html = None
            try:
                req = urllib.request.Request(target_url, headers=primary_headers)
                with urllib.request.urlopen(req, timeout=10) as response:
                    html = response.read().decode('utf-8', errors='ignore')
            except Exception as e:
                try:
                    req = urllib.request.Request(target_url, headers=fallback_headers)
                    with urllib.request.urlopen(req, timeout=10) as response:
                        html = response.read().decode('utf-8', errors='ignore')
                except Exception as fallback_err:
                    raise Exception(f"Error fetching URL. Primary: {e}. Fallback: {fallback_err}")

            # Extraer Título
            title_match = re.search(r'<h1.*?>(.*?)</h1>', html, re.DOTALL)
            title = title_match.group(1) if title_match else "Noticia"
            title = re.sub('<.*?>', '', title).strip()
            title = html_module.unescape(title)

            # Extraemos imágenes del artículo, incluidas las de carga diferida.
            images = extract_images(html, target_url)

            # Extraer y limpiar párrafos (JSON-LD o HTML tradicional).
            final_paragraphs = extract_paragraphs_from_html(html)

            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({
                "title": title,
                "paragraphs": final_paragraphs,
                "images": images
            }).encode('utf-8'))

        except Exception as e:
            self.send_response(500)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode('utf-8'))
        return
