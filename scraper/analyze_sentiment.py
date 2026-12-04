import re
import os
import json
import random
import time
from groq import Groq
from mistralai.client.sdk import Mistral
from dotenv import load_dotenv
from key_rotator import get_next_key, is_rate_limit_error, report_rate_limit_error
from grammar_cleaner import fix_grammar_errors

load_dotenv()

# Configuramos el modelo de Mistral para valoración y auditorías
MISTRAL_MODEL = os.getenv("MISTRAL_MODEL", "open-mistral-nemo")

# Repartimos el trabajo entre modelos para no consumir un único cupo diario de Groq:
# qwen para reescritura y traducción (calidad periodística) y gpt-oss para el resto.
MODEL_REWRITE = os.getenv("GROQ_MODEL_REWRITE", "qwen/qwen3.8-27b")
MODEL_TRANSLATE = os.getenv("GROQ_MODEL_TRANSLATE", "qwen/qwen3.8-27b")
MODEL_SENTIMENT = os.getenv("GROQ_MODEL_SENTIMENT", "openai/gpt-oss-20b")
MODEL_AUDIT = os.getenv("GROQ_MODEL_AUDIT", "openai/gpt-oss-120b")


def reasoning_body(model):
    """Los gpt-oss razonan con low/medium/high; qwen acepta desactivar el razonamiento."""
    if model.startswith("openai/gpt-oss"):
        return {"reasoning_effort": "low"}
    return {"reasoning_effort": "none"}

def clean_thinking_tags(text):
    """Elimina bloques <think>...</think> que genera Qwen en modo thinking."""
    if not text:
        return text
    return re.sub(r'<think>[\s\S]*?(?:</think>|$)', '', text).strip()


def normalize_sentiment_result(data):
    """Valida la respuesta del LLM y mantiene la coherencia entre etiqueta y score."""
    valid_categories = {
        'Política', 'Economía', 'Sociedad', 'Deportes',
        'Cultura', 'Sucesos', 'Urbanismo',
    }
    sentiment = str(data.get('sentiment', 'neutral')).lower()
    if sentiment not in {'positiva', 'negativa', 'neutral'}:
        sentiment = 'neutral'

    try:
        score = max(-1.0, min(1.0, float(data.get('score', 0.0))))
    except (TypeError, ValueError):
        score = 0.0

    if sentiment == 'positiva':
        score = max(0.05, abs(score))
    elif sentiment == 'negativa':
        score = min(-0.05, -abs(score))
    else:
        score = 0.0

    category = data.get('category', 'Sociedad')
    if category not in valid_categories:
        category = 'Sociedad'

    return sentiment, round(score, 4), category


def analyze_sentiment(text, strict=False):
    """Analiza el sentimiento y la categoría. Usa Mistral primero; si falla, Groq/Qwen como fallback."""
    if not text:
        return 'neutral', 0.0, 'Sociedad'

    system_prompt = """Eres un clasificador experto de noticias de Vitoria-Gasteiz y Álava.
Responde ÚNICAMENTE en JSON: {"sentiment": "positiva/negativa/neutral", "score": -1.0 a 1.0, "category": "Política/Economía/Sociedad/Deportes/Cultura/Sucesos/Urbanismo"}

Valora el hecho principal y sus consecuencias, no palabras aisladas ni el tono del medio. Dos textos sobre el mismo hecho deben recibir una valoración equivalente.
- POSITIVA: el hecho aporta un beneficio claro, una mejora, una celebración o un logro.
- NEGATIVA: el hecho causa daño, riesgo, conflicto, pérdida, delito, accidente o deterioro.
- NEUTRAL: información descriptiva, anuncios o hechos sin un efecto claramente favorable o perjudicial.

REGLA EDITORIAL RELIGIOSA:
- Clasifica como NEGATIVA con score -0.8 las noticias cuyo asunto principal sea la Iglesia como institución, el clero, curas, obispos, la diócesis, doctrina religiosa, congregaciones o conflictos internos religiosos.
- EXCEPCIÓN: no apliques esa penalización cuando la referencia religiosa sea solo el contexto de fiestas patronales o celebraciones en honor a santos, conciertos, exposiciones, visitas culturales, patrimonio, turismo o actos sociales, vecinales, benéficos o culturales celebrados en una iglesia o edificio religioso. En esos casos valora normalmente el hecho principal.
- No interpretes apellidos como Iglesias ni palabras parecidas a términos religiosos como una referencia a la religión."""

    # Intentamos primero con Mistral
    mistral_keys = get_mistral_sentiment_keys()
    if mistral_keys:
        for attempt in range(3):
            api_key = None
            try:
                api_key = get_next_key(mistral_keys, "mistral_sentiment")
                if not api_key:
                    break
                client = Mistral(api_key=api_key)
                completion = client.chat.complete(
                    model=MISTRAL_MODEL,
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": text[:4000]}],
                    temperature=0.0,
                    response_format={"type": "json_object"},
                )
                raw_response = clean_thinking_tags(completion.choices[0].message.content)
                data = json.loads(raw_response)
                return normalize_sentiment_result(data)
            except Exception as e:
                if api_key and is_rate_limit_error(e):
                    report_rate_limit_error(api_key, e)
                if attempt == 2:
                    print(f"[Mistral FAIL valoración]: {e}. Probando fallback con Groq...", flush=True)
                else:
                    time.sleep(2)

    # Fallback: Groq con el modelo dedicado a valoración
    groq_keys = get_groq_valoracion_keys()
    if groq_keys:
        attempts = max(3, len(groq_keys))
        for attempt in range(attempts):
            api_key = None
            try:
                api_key = get_next_key(groq_keys, "groq_valoracion")
                if not api_key:
                    break
                client = Groq(api_key=api_key)
                completion = client.chat.completions.create(
                    model=MODEL_SENTIMENT,
                    messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": text[:4000]}],
                    temperature=0.0,
                    max_tokens=400,
                    extra_body=reasoning_body(MODEL_SENTIMENT),
                )
                raw_response = clean_thinking_tags(completion.choices[0].message.content)
                data = json.loads(raw_response)
                return normalize_sentiment_result(data)
            except Exception as e:
                is_rate_limit = is_rate_limit_error(e)
                if api_key and is_rate_limit:
                    report_rate_limit_error(api_key, e)
                wait = 6 if is_rate_limit else 2
                if attempt == attempts - 1:
                    print(f"[Groq FAIL valoración]: {e}.", flush=True)
                else:
                    time.sleep(wait)

    if strict:
        raise RuntimeError('Error clasificando: Mistral y Groq fallaron')
    print("Error clasificando con Mistral y Groq. Dejamos la noticia como neutral.", flush=True)
    return 'neutral', 0.0, 'Sociedad'


def sanitize_media_references(text):
    """
    Reemplaza menciones explícitas a medios de comunicación por expresiones neutras como 'este medio'.
    """
    if not text:
        return text
    
    # Lista de tuplas con (patrón_regex, reemplazo)
    # Buscamos variaciones comunes de los nombres de los medios con límites de palabra (\b)
    replacements = [
        (r'\bDiario de Noticias de [Áá]lava\b', 'este medio'),
        (r'\bDiario de Noticias\b', 'este medio'),
        (r'\bNoticias de [Áá]lava\b', 'este medio'),
        (r'\bEl Correo de [Áá]lava\b', 'este medio'),
        (r'\bEl Correo\b', 'este medio'),
        (r'\bGasteiz\s*Hoy\b', 'este medio'),
        (r'\bGasteizHoy\b', 'este medio'),
        (r'\bDiario de [Áá]lava\b', 'este medio')
    ]
    
    sanitized = text
    for pattern, repl in replacements:
        sanitized = re.sub(pattern, repl, sanitized, flags=re.IGNORECASE)
        
    return sanitized


def is_headline_rewritten(original_title, candidate_title):
    """Comprueba que el titular cambie más allá de mayúsculas o puntuación."""
    def normalize(title):
        clean_title = re.sub(r'[^\w\s]', ' ', (title or '').casefold())
        return re.sub(r'\s+', ' ', clean_title).strip()

    original_normalized = normalize(original_title)
    candidate_normalized = normalize(candidate_title)
    return bool(candidate_normalized and candidate_normalized != original_normalized)


def rewrite_headline(title):
    """Reescribe y audita un titular frente a su versión original."""
    title_rw = _rewrite_chunk(title, "TÍTULO")
    if title_rw:
        title_rw = title_rw.split('\n')[0].strip()
        print("      - Auditando titular con Mistral frente al original...", flush=True)
        title_rw = verify_headline_with_mistral(
            original_title=title,
            rewritten_title=title_rw,
        )

    return title_rw or title


def rewrite_article(title, body):
    """Reescribe un artículo completo, manejando el título y el cuerpo por fragmentos de párrafos."""
    title_rw = rewrite_headline(title)
    
    # Dividir el cuerpo en fragmentos que respeten los párrafos
    paragraphs = body.split('\n\n')
    chunks = []
    current_chunk = []
    current_length = 0
    
    for p in paragraphs:
        if not p.strip(): continue
        if current_length + len(p) > 3500 and current_chunk:
            chunks.append("\n\n".join(current_chunk))
            current_chunk = [p]
            current_length = len(p)
        else:
            current_chunk.append(p)
            current_length += len(p) + 2
            
    if current_chunk:
        chunks.append("\n\n".join(current_chunk))

    # Limitamos a un máximo de fragmentos para no saturar las APIs ni exceder tiempos
    max_chunks = 4
    if len(chunks) > max_chunks:
        print(f"      [AVISO] Artículo excesivamente largo ({len(chunks)} fragmentos). Limitamos a los primeros {max_chunks} fragmentos.", flush=True)
        chunks = chunks[:max_chunks]

    rewritten_chunks = []
    for i, chunk in enumerate(chunks):
        print(f"      - Reescribiendo fragmento {i+1}/{len(chunks)}...", flush=True)
        rw_chunk = _rewrite_chunk(chunk, "CUERPO", context_title=title_rw or title)
        rewritten_chunks.append(rw_chunk or chunk)
        if len(chunks) > 1: time.sleep(0.5)
        
    final_title = title_rw or title
    final_body = "\n\n".join(rewritten_chunks)
    
    # Capa de seguridad final: sanitizar siempre, incluso si hubo fallback a partes originales
    final_title = fix_grammar_errors(sanitize_media_references(final_title))
    final_body = fix_grammar_errors(sanitize_media_references(final_body))
    
    return final_title, final_body

def _rewrite_chunk(text, type_label, context_title=None):
    keys = [
        os.environ.get("GROQ_REWRITE_2"), os.environ.get("GROQ_REWRITE_3"),
        os.environ.get("GROQ_REWRITE_KEY"), os.environ.get("groq_KEY"), 
        os.environ.get("GROQ_TRANSLATION_KEY"), os.environ.get("GROQ_POLISH_KEY"),
        os.environ.get("GROQ_EUSKERA2"), os.environ.get("GROQ_POLISH2"),
        os.environ.get("GROQ_API_KEY")
    ]
    keys.extend(get_extra_keys())
    valid_keys = [k for k in keys if k]
    if not valid_keys:
        return None

    max_attempts = max(3, len(valid_keys))
    for attempt in range(max_attempts):
        api_key = None
        try:
            api_key = get_next_key(valid_keys, "rewrite")
            if not api_key:
                print("      [Groq Rewrite] Todas las claves están agotadas; dejamos el fragmento sin reescribir.", flush=True)
                break
            client = Groq(api_key=api_key)
              
            if type_label == "TÍTULO":
                style_instructions = """1. BREVEDAD CRÍTICA: El titular debe ser directo, impactante y de longitud similar al original (máximo 12-15 palabras).
                2. SÍNTESIS: Capta la esencia de la noticia en una sola frase potente. No des rodeos.
                3. REESCRITURA OBLIGATORIA: El resultado no puede ser igual al original ni limitarse a cambiar mayúsculas o puntuación. Cambia la construcción de la oración, el orden de sus elementos o utiliza sinónimos fieles al significado.
                4. FIDELIDAD: Conserva exactamente los nombres, cifras, fechas, lugares y hechos. No añadas calificativos, causas, consecuencias ni datos que no estén en el original.
                5. CONJUGACIÓN CORRECTA: Usa siempre verbos conjugados correctamente en castellano de España (por ejemplo: 'se vuelca' y NUNCA 'se volca', 'vuelco' y NUNCA 'volcamiento')."""
            else:
                style_instructions = """1. REESTRUCTURA TOTAL: No te limites a cambiar palabras. Cambia el orden de las ideas y la construcción de las frases. Estilo narrativo propio.
                2. FIDELIDAD ESTRICTA A LOS DATOS: NO ELIMINES NINGÚN DATO RELEVANTE Y NO INVENTES NADA. Si el texto original menciona proyectos específicos, nombres de calles, cifras, listas de medidas o promesas pendientes, DEBEN aparecer íntegramente en la reescritura. Está totalmente prohibido añadir datos, servicios o detalles ficticios.
                3. EXTENSIÓN: El texto reescrito debe tener una longitud similar o superior al original. Está prohibido resumir eliminando detalles técnicos o enumeraciones.
                4. RIQUEZA LÉXICA Y CONJUGACIÓN IMPECABLE: Evita muletillas y usa un lenguaje profesional con conjugaciones correctas en español (por ejemplo: 'se vuelca' en lugar de 'se volca', 'vuelco' en lugar de 'volcamiento', 'se fuerza' en lugar de 'se forza')."""

            system_prompt = f"""Eres un Periodista de Investigación y Redactor Senior experto en la actualidad de Vitoria-Gasteiz.
            Tu tarea es TRANSFORMAR el siguiente {type_label} en una pieza periodística original, evitando el estilo de agencia de noticias.

            INSTRUCCIONES DE ESTILO PARA {type_label}:
            {style_instructions}
            
            REGLAS INNEGOCIABLES Y ESTRICTAS:
            - INTEGRIDAD Y COMPROBACIÓN DE DATOS: Todos los nombres, cifras, fechas, lugares y cargos deben ser 100% EXACTOS y provenir únicamente del texto original.
            - PROHIBIDO INVENTAR O ALUCINAR INFORMACIÓN: No inventes ningún dato, servicio público, aplicación web, mapa interactivo, enlace de descarga o detalle de conveniencia que no se mencione explícitamente en el texto original. Limítate strictly a los hechos narrados.
            - PROHIBIDO RESUMIR: No omitas listas, enumeraciones de proyectos ni detalles técnicos. Si el original es largo, la reescritura debe ser larga.
            - PROHIBIDO utilizar la expresión "en el corazón de Vitoria-Gasteiz" o similares muletillas geográficas repetitivas. Busca alternativas originales.
            - PROHIBIDO mencionar de forma literal los nombres de medios de comunicación de origen (como "Gasteiz Hoy", "El Correo", "Diario de Noticias", "Diario de Noticias de Álava", "Noticias de Álava", "Diario de Álava", etc.). Si el texto original hace referencia a ellos o a sus periodistas, debes sustituir dicha mención por una expresión neutra como "este medio", "el citado diario", "este periódico" o "este canal". Tampoco incluyas frases de autobombo o firmas periodísticas al final del texto.
            - CORRECCIÓN GRAMATICAL: Usa español impecable. Está prohibido usar invenciones o malas conjugaciones como 'se volca', 'se forza', 'se colga', 'se apreta' o 'volcamiento'.
            - CITAS: Si hay declaraciones entre comillas, mantén su esencia o integridad.
            
            REGLA DE FORMATO ABSOLUTA:
            Responde ÚNICAMENTE con el texto transformado.
            NO incluyas introducciones, explicaciones, comentarios, notas al pie, ni etiquetas markdown (como ``` o similares).
            Tu respuesta debe ser de forma directa el texto reescrito."""

            user_content = text
            if context_title and type_label == "CUERPO":
                user_content = f"NOTICIA: {context_title}\n\nTEXTO A REESCRIBIR:\n{text}"

            completion = client.chat.completions.create(
                model=MODEL_REWRITE,
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_content}],
                temperature=0.6,
                max_tokens=4000,
                extra_body=reasoning_body(MODEL_REWRITE)
            )
            
            rewritten = completion.choices[0].message.content.strip()
            
            # Limpiar posibles bloques de razonamiento si los hubiera
            rewritten = clean_thinking_tags(rewritten)
            
            # Si el modelo por error devolvió el texto envuelto en comillas, las quitamos
            if rewritten.startswith('"') and rewritten.endswith('"'):
                rewritten = rewritten[1:-1].strip()
            
            if rewritten and type_label == "CUERPO" and len(rewritten) < len(text) * 0.5:
                print(f"      [RECHAZO LONGITUD] Fragmento reescrito demasiado corto ({len(rewritten)} < {int(len(text)*0.5)}) en intento {attempt+1}", flush=True)
                if attempt < max_attempts - 1: continue

            if rewritten:
                rewritten = sanitize_media_references(rewritten)
                rewritten = fix_grammar_errors(rewritten)

            if type_label == "TÍTULO" and not is_headline_rewritten(text, rewritten):
                print(
                    f"      [RECHAZO TITULAR] El modelo devolvió el titular original en el intento {attempt + 1}",
                    flush=True,
                )
                if attempt < min(max_attempts, 3) - 1:
                    continue

            return rewritten
        except Exception as e:
            if is_rate_limit_error(e):
                report_rate_limit_error(api_key, e)
                if attempt < max_attempts - 1:
                    print(f"      [Rate Limit Groq] Probando siguiente clave de reescritura en rotación...", flush=True)
                    continue
                else:
                    time.sleep(3)
            elif attempt < max_attempts - 1:
                time.sleep(1)
            else:
                print(f"      [ERROR _rewrite_chunk] Todos los intentos fallaron: {e}", flush=True)
            
    return None


def _split_text(text, max_chars):
    # Esta función se mantiene por compatibilidad si se usa en otros sitios, 
    # aunque ahora rewrite_article implementa su propia lógica de párrafos.
    if not text: return []
    chunks = []
    while text:
        if len(text) <= max_chars: chunks.append(text); break
        split_at = text.rfind('\n\n', 0, max_chars)
        if split_at == -1: split_at = text.rfind('\n', 0, max_chars)
        if split_at == -1: split_at = text.rfind('. ', 0, max_chars)
        if split_at == -1: split_at = max_chars
        chunks.append(text[:split_at].strip())
        text = text[split_at:].strip()
    return chunks


def get_extra_keys():
    """Obtiene todas las claves genéricas extras (GROQ_EXTRA1 a GROQ_EXTRA10), soportando varios formatos."""
    extra_keys = []
    for i in range(1, 11):
        val = (
            os.environ.get(f"GROQ_EXTRA{i}") or 
            os.environ.get(f"groq_extra{i}") or 
            os.environ.get(f"GROQ_EXTRA_{i}") or 
            os.environ.get(f"groq_extra_{i}")
        )
        if val and val not in extra_keys:
            extra_keys.append(val)
    return extra_keys


def get_mistral_sentiment_keys():
    """Obtiene las claves dedicadas a la valoración y elimina duplicados."""
    keys = []
    for var in ["MISTRAL_VALORACION", "MISTRAL_VALORACION2"]:
        value = os.environ.get(var)
        if value and value not in keys:
            keys.append(value)
    return keys


def get_groq_valoracion_keys():
    """Prioriza la clave nueva de Groq; si no existe, usa las anteriores."""
    nueva = os.environ.get("NUEVA_GROQ_VALORACION1")
    if nueva:
        return [nueva]
    keys = []
    for var in ["GROQ_VALORACION1", "GROQ_VALORACION2"]:
        val = os.environ.get(var)
        if val and val not in keys:
            keys.append(val)
    return keys


def get_mistral_keys():
    """Obtiene todas las claves de Mistral (MISTRAL_API_KEY, MISTRAL_KEY, MISTRAL1 a MISTRAL10) para rotación."""
    keys = []
    for var in ["MISTRAL_API_KEY", "MISTRAL_KEY", "MISTRAL_TITULARES", "MISTRAL_SECRET"]:
        val = os.environ.get(var)
        if val and val not in keys:
            keys.append(val)
    for i in range(1, 11):
        val = os.environ.get(f"MISTRAL{i}") or os.environ.get(f"mistral{i}")
        if val and val not in keys:
            keys.append(val)
    return keys


def get_groq_titulares_keys():
    """Obtiene las claves de Groq como fallback para la auditoría de titulares."""
    keys = []
    val = os.environ.get("GROQ_TITULARES")
    if val:
        keys.append(val)
    return keys


def verify_headline_with_mistral(original_title, rewritten_title):
    """
    Verifica con Mistral que el titular reescrito guarde estricta fidelidad con el titular original
    y que sea totalmente correcto a nivel gramatical en castellano.
    Compara ÚNICAMENTE el titular original y el reescrito para minimizar consumo de tokens.
    """
    mistral_keys = get_mistral_keys()
    if not mistral_keys:
        return fix_grammar_errors(sanitize_media_references(rewritten_title))

    system_prompt = """Eres un Editor Jefe Periodístico especializado en veracidad e integridad informativa.
Tu tarea es auditar y verificar un TITULAR REESCRITO comparándolo con el TITULAR ORIGINAL de la fuente.

REGLAS DE AUDITORÍA:
1. FIDELIDAD TEMÁTICA STRICTA: El titular reescrito debe tratar EXACTAMENTE del mismo suceso, noticia o hecho que el titular original. Si el titular reescrito inventa datos, habla de un tema diferente o cambia el significado de la noticia, ES UN RECHAZO por alucinación. En ese caso, debes proponer una adaptación fiel del titular original.
2. CORRECCIÓN GRAMATICAL: El titular debe ser gramaticalmente perfecto en castellano de España (ej: 'se vuelca' y NUNCA 'se volca', 'vuelco' y NUNCA 'volcamiento', 'se fuerza' y NUNCA 'se forza').
3. SÍNTESIS: Mantén un tono directo y profesional (máximo 12-15 palabras).
4. REESCRITURA REAL: El titular final no puede copiar literalmente el original ni cambiar únicamente mayúsculas o puntuación. Debe usar otra construcción, alterar el orden de sus elementos o emplear sinónimos fieles.
5. CERO INVENCIONES: No añadas datos, nombres, cifras, fechas, lugares, causas, consecuencias, valoraciones ni calificativos ausentes en el titular original.

Formato de respuesta JSON obligatorio:
{
  "is_faithful": true/false,
  "is_rewritten": true/false,
  "final_title": "El titular verificado, fiel y correcto"
}"""

    user_content = f"TITULAR ORIGINAL (Fuente):\n{original_title}\n\nTITULAR REESCRITO A AUDITAR:\n{rewritten_title}"

    max_attempts = max(3, len(mistral_keys))
    for attempt in range(max_attempts):
        api_key = None
        try:
            api_key = get_next_key(mistral_keys, "mistral_headline")
            if not api_key:
                break
            client = Mistral(api_key=api_key)

            response = client.chat.complete(
                model=MISTRAL_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )

            raw_text = clean_thinking_tags(response.choices[0].message.content)
            data = json.loads(raw_text)

            final_title = data.get("final_title") or (rewritten_title if data.get("is_faithful") else original_title)
            final_title = final_title.strip()
            if final_title.startswith('"') and final_title.endswith('"'):
                final_title = final_title[1:-1].strip()

            final_title = fix_grammar_errors(sanitize_media_references(final_title))

            if not is_headline_rewritten(original_title, final_title):
                print(
                    "      [Mistral REINTENTO] El titular sigue siendo igual al original.",
                    flush=True,
                )
                if attempt < max_attempts - 1:
                    continue

            if not data.get("is_faithful", True):
                print(f"      [Mistral ALERTA] Alucinación detectada en titular. Corregido a: '{final_title}'", flush=True)
            else:
                print(f"      [Mistral OK] Titular auditado y verificado correctamente.", flush=True)

            return final_title

        except Exception as e:
            if api_key and is_rate_limit_error(e):
                report_rate_limit_error(api_key, e)
                if attempt < max_attempts - 1:
                    print(f"      [Mistral Rate Limit] Probando siguiente clave en rotación...", flush=True)
                    continue
                else:
                    time.sleep(3)
            elif attempt < max_attempts - 1:
                time.sleep(1)
            else:
                print(f"      [Mistral FAIL Auditoría Titular]: {e}", flush=True)

    # Fallback: Groq con Qwen3.8-27b si Mistral falló completamente
    groq_keys = get_groq_titulares_keys()
    if groq_keys:
        groq_max = max(2, len(groq_keys))
        for attempt in range(groq_max):
            api_key = None
            try:
                api_key = get_next_key(groq_keys, "groq_titulares")
                if not api_key:
                    break
                client = Groq(api_key=api_key)
                response = client.chat.completions.create(
                    model=MODEL_AUDIT,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_content}
                    ],
                    temperature=0.1,
                    max_tokens=400,
                    extra_body=reasoning_body(MODEL_AUDIT),
                )
                raw_text = clean_thinking_tags(response.choices[0].message.content)
                data = json.loads(raw_text)

                final_title = data.get("final_title") or (rewritten_title if data.get("is_faithful") else original_title)
                final_title = final_title.strip()
                if final_title.startswith('"') and final_title.endswith('"'):
                    final_title = final_title[1:-1].strip()

                final_title = fix_grammar_errors(sanitize_media_references(final_title))

                if not is_headline_rewritten(original_title, final_title):
                    if attempt < groq_max - 1:
                        continue

                print(f"      [Groq OK] Titular auditado con Qwen fallback.", flush=True)
                return final_title

            except Exception as e:
                if api_key and is_rate_limit_error(e):
                    report_rate_limit_error(api_key, e)
                print(f"      [Groq FAIL Auditoría Titular]: {e}", flush=True)

    return fix_grammar_errors(sanitize_media_references(rewritten_title))


def verify_translation_with_mistral(original_text, translated_text, target_lang, type_label):
    """Verifica y corrige una traducción usando Mistral como segundo modelo.
    
    Recibe el texto original (ES) y la traducción de Groq, y devuelve
    la traducción corregida o la misma si era correcta.
    """
    mistral_keys = get_mistral_keys()
    if not mistral_keys:
        print("      [Mistral] No hay keys configuradas, se omite verificación.", flush=True)
        return translated_text
    
    # Nombres de idioma para el prompt
    lang_names = {
        "eu": "Basque (euskara batua)",
        "pl": "Polish (język polski)",
        "fr": "French (français)",
        "en": "English"
    }
    lang_name = lang_names.get(target_lang, target_lang)
    type_desc = "title" if type_label == "TÍTULO" else "body"
    
    # Instrucciones especiales para euskera
    extra_rules = ""
    if target_lang == "eu":
        extra_rules = "\n- In Basque, 'Vitoria' alone MUST be 'Gasteiz'. Keep 'Vitoria-Gasteiz' unchanged."
    
    system_prompt = f"""You are a professional translation reviewer and copyeditor. Your job is to verify, polish, and correct a Spanish-to-{lang_name} translation of a news article {type_desc}.

Rules:
- Compare the ORIGINAL Spanish text with the TRANSLATION provided.
- Check for and correct any grammatical errors, spelling mistakes, punctuation issues, or mistranslations.
- Check for and correct robotic or overly literal phrasing. Ensure the text flows naturally and sounds like it was written directly by a native speaker of {lang_name} while keeping the original meaning.
- Enhance the style to match that of a professional news report.
- If the translation is already fully accurate, natural, and stylistically correct, return it EXACTLY as-is.
- Respond ONLY with the final verified/corrected {lang_name} text. No explanations, no comments, no markup.
- Keep proper names, numbers, places, streets, and dates intact.{extra_rules}"""

    user_content = f"ORIGINAL (Spanish):\n{original_text}\n\nTRANSLATION ({lang_name}):\n{translated_text}"
    
    max_attempts = max(3, len(mistral_keys))
    for attempt in range(max_attempts):
        api_key = None
        try:
            api_key = get_next_key(mistral_keys, "mistral")
            if not api_key:
                break
            client = Mistral(api_key=api_key)
            
            response = client.chat.complete(
                model=MISTRAL_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                temperature=0.1
            )
            
            verified = response.choices[0].message.content.strip()
            if verified:
                # Limpiar comillas innecesarias
                if verified.startswith('"') and verified.endswith('"'):
                    verified = verified[1:-1].strip()
                print(f"      [Mistral OK] Verificacion completada.", flush=True)
                return verified
                
        except Exception as e:
            if api_key and is_rate_limit_error(e):
                report_rate_limit_error(api_key, e)
                if attempt < max_attempts - 1:
                    print(f"      [Mistral Rate Limit] Probando siguiente clave Mistral en rotación...", flush=True)
                    continue
                else:
                    time.sleep(3)
            elif attempt < max_attempts - 1:
                time.sleep(1)
            else:
                print(f"      [Mistral FAIL] Error verificando ({type_label}): {e}", flush=True)
    
    # Si falla Mistral, devolvemos la traducción de Groq sin modificar
    print(f"      [Mistral FAIL] No se pudo verificar, se usa traduccion de Groq.", flush=True)
    return translated_text


def get_translation_keys(target_lang):
    """Obtenemos todas las claves de API de Groq configuradas para un idioma específico."""
    prefixes = {
        "eu": "TRADUCCION_EUSKARA",
        "pl": "TRADUCCION_POLACO",
        "fr": "TRADUCCION_FRANCAIS",
        "en": "TRADUCCION_ENGLISH"
    }
    
    prefix = prefixes.get(target_lang)
    if not prefix:
        return []
        
    keys = []
    
    # 1. Variables de entorno dedicadas o alias configurados en secrets
    alias_map = {
        "eu": ["GROQ_EUSKERA2", "GROQ_EUSKERA"],
        "pl": ["GROQ_POLISH_KEY", "GROQ_POLISH2", "GROQ_POLISH"],
        "fr": ["GROQ_FRANCAIS", "GROQ_FRANCAIS2"],
        "en": ["GROQ_TRANSLATION_KEY", "GROQ_ENGLISH"]
    }
    for alias_var in alias_map.get(target_lang, []):
        val = os.environ.get(alias_var)
        if val and val not in keys:
            keys.append(val)

    # 2. Clave base estándar (ej. TRADUCCION_FRANCAIS)
    base_key = os.environ.get(prefix)
    if base_key and base_key not in keys:
        keys.append(base_key)
        
    # 3. Claves numeradas estándar (ej. TRADUCCION_FRANCAIS1..10)
    for i in range(1, 11):
        key_name = f"{prefix}{i}"
        key_val = os.environ.get(key_name)
        if key_val and key_val not in keys:
            keys.append(key_val)
            
    # 4. Mezclar las claves genéricas extras como fallback
    for extra_key in get_extra_keys():
        if extra_key not in keys:
            keys.append(extra_key)
            
    return keys


def replace_vitoria_basque(text):
    """Reemplaza Vitoria y sus declinaciones en euskera por Gasteiz y sus declinaciones correctas,
    protegiendo 'Vitoria-Gasteiz' de ser alterado."""
    if not text:
        return text
        
    # Proteger temporalmente Vitoria-Gasteiz (incluidas declinaciones)
    def protect(m):
        return m.group(0).replace("Vitoria-Gasteiz", "___VG___").replace("Vitoria - Gasteiz", "___VG_SPACE___")
        
    text_temp = re.sub(r'\bVitoria\s*-\s*Gasteiz[a-zA-Z]*\b', protect, text, flags=re.IGNORECASE)
    
    declensions = [
        (r'\bVitoriakoak\b', 'Gasteizkoak'),
        (r'\bVitoriakoari\b', 'Gasteizkoari'),
        (r'\bVitoriakoei\b', 'Gasteizkoei'),
        (r'\bVitoriakoa\b', 'Gasteizkoa'),
        (r'\bVitoriako\b', 'Gasteizko'),
        (r'\bVitoriak\b', 'Gasteizek'),
        (r'\bVitorian\b', 'Gasteizen'),
        (r'\bVitoriara\b', 'Gasteizera'),
        (r'\bVitoriatik\b', 'Gasteiztik'),
        (r'\bVitoriari\b', 'Gasteizi'),
        (r'\bVitoriarrak\b', 'Gasteiztarrak'),
        (r'\bVitoriarra\b', 'Gasteiztarra'),
        (r'\bVitoriar\b', 'Gasteiztar'),
        (r'\bVitoria\b', 'Gasteiz')
    ]
    
    for pattern, repl in declensions:
        def case_repl(match):
            m = match.group(0)
            if m[0].isupper():
                return repl
            return repl.lower()
        text_temp = re.sub(pattern, case_repl, text_temp, flags=re.IGNORECASE)
        
    # Restaurar
    text_temp = text_temp.replace("___VG___", "Vitoria-Gasteiz").replace("___VG_SPACE___", "Vitoria - Gasteiz")
    return text_temp


COMBINED_TITLE_TAG = "<<<TITLE>>>"
COMBINED_BODY_TAG = "<<<BODY>>>"


def _split_body_chunks(body, max_chars=3500, max_chunks=4):
    """Dividimos el cuerpo en fragmentos que respetan los párrafos."""
    if not body or not body.strip():
        return []
    paragraphs = body.split('\n\n')
    chunks = []
    current_chunk = []
    current_length = 0
    for paragraph in paragraphs:
        if not paragraph.strip():
            continue
        if current_length + len(paragraph) > max_chars and current_chunk:
            chunks.append("\n\n".join(current_chunk))
            current_chunk = [paragraph]
            current_length = len(paragraph)
        else:
            current_chunk.append(paragraph)
            current_length += len(paragraph) + 2
    if current_chunk:
        chunks.append("\n\n".join(current_chunk))
    if len(chunks) > max_chunks:
        print(f"      [AVISO] Artículo excesivamente largo ({len(chunks)} fragmentos). Limitamos a los primeros {max_chunks} fragmentos.", flush=True)
        chunks = chunks[:max_chunks]
    return chunks


def _parse_combined_translation(raw, original_body):
    """Separamos titular y cuerpo de una respuesta con marcadores."""
    text = clean_thinking_tags(raw or "")
    title_match = re.search(re.escape(COMBINED_TITLE_TAG), text, re.IGNORECASE)
    body_match = re.search(re.escape(COMBINED_BODY_TAG), text, re.IGNORECASE)
    if not title_match or not body_match or body_match.start() < title_match.end():
        return None

    title = text[title_match.end():body_match.start()].strip().strip('"').strip()
    body = text[body_match.end():].strip()
    body = re.sub(r"^```[a-zA-Z]*\n?", "", body)
    body = re.sub(r"\n?```$", "", body).strip().strip('"').strip()

    if not title or not body:
        return None
    # Descartamos respuestas truncadas o que resumen en exceso
    if len(body) < max(40, int(len(original_body) * 0.35)):
        return None
    return title, body


def translate_title_and_body(title, body_chunk, target_lang):
    """
    Traducimos titular y primer fragmento del cuerpo en una única petición por idioma.
    Recortamos así la mitad de llamadas a Groq sin perder la verificación de Mistral.
    """
    lang_names = {
        "eu": ("Basque (euskara batua)", "Spanish-Basque"),
        "pl": ("Polish (język polski)", "Spanish-Polish"),
        "fr": ("French (français)", "Spanish-French"),
        "en": ("English", "Spanish-English"),
    }
    lang_info = lang_names.get(target_lang)
    if not lang_info:
        return None
    lang_name, pair_desc = lang_info

    keys = get_translation_keys(target_lang)
    if not keys:
        return None

    extra_instructions = ""
    if target_lang == "eu":
        extra_instructions = "\n5. In Basque, 'Vitoria' alone MUST be 'Gasteiz'. Keep 'Vitoria-Gasteiz' unchanged."

    system_prompt = f"""You are a professional bilingual translator specializing in {pair_desc} translation. You translate a Spanish news item into {lang_name}.

Return the translation using exactly these markers, with nothing before, between or after them:
{COMBINED_TITLE_TAG}
<translated title>
{COMBINED_BODY_TAG}
<translated body>

Rules:
1. Translate the title and the body faithfully and naturally.
2. Keep proper names, exact numbers, places, streets and dates intact.
3. Do not summarise, omit details or add information.
4. Do not add explanations, comments, notes or markdown fences.{extra_instructions}"""

    user_content = f"TITLE (Spanish):\n{title}\n\nBODY (Spanish):\n{body_chunk}"

    max_attempts = max(3, len(keys))
    for attempt in range(max_attempts):
        api_key = None
        try:
            api_key = get_next_key(keys, f"trans_{target_lang}")
            if not api_key:
                return None
            client = Groq(api_key=api_key)
            completion = client.chat.completions.create(
                model=MODEL_TRANSLATE,
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_content}],
                temperature=0.2,
                extra_body=reasoning_body(MODEL_TRANSLATE),
            )
            parsed = _parse_combined_translation(
                completion.choices[0].message.content, body_chunk
            )
            if not parsed:
                print(f"      [Traducción combinada {target_lang}] Respuesta sin marcadores válidos en el intento {attempt + 1}.", flush=True)
                if attempt < max_attempts - 1:
                    time.sleep(1)
                continue

            title_tr, body_tr = parsed
            title_tr = verify_translation_with_mistral(title, title_tr, target_lang, "TÍTULO")
            body_tr = verify_translation_with_mistral(body_chunk, body_tr, target_lang, "CUERPO")
            if target_lang == "eu":
                title_tr = replace_vitoria_basque(title_tr)
                body_tr = replace_vitoria_basque(body_tr)
            return title_tr, body_tr
        except Exception as e:
            if api_key and is_rate_limit_error(e):
                report_rate_limit_error(api_key, e)
                if attempt < max_attempts - 1:
                    continue
            time.sleep(1)

    return None


def translate_text(text, target_lang, type_label, context_title=None):
    """Traduce un fragmento de texto al euskera ('eu'), polaco ('pl'), francés ('fr') o inglés ('en') usando las llaves dedicadas."""
    max_retries = 3
    model_name = MODEL_TRANSLATE
    
    if target_lang == "eu":
        lang_name = "Basque (euskara batua)"
        pair_desc = "Spanish-Basque"
        title_context_label = "BASQUE TITLE CONTEXT"
    elif target_lang == "pl":
        lang_name = "Polish (język polski)"
        pair_desc = "Spanish-Polish"
        title_context_label = "POLISH TITLE CONTEXT"
    elif target_lang == "fr":
        lang_name = "French (français)"
        pair_desc = "Spanish-French"
        title_context_label = "FRENCH TITLE CONTEXT"
    elif target_lang == "en":
        lang_name = "English (English)"
        pair_desc = "Spanish-English"
        title_context_label = "ENGLISH TITLE CONTEXT"
    else:
        print(f"Error: Idioma destino '{target_lang}' no soportado.", flush=True)
        return None
        
    valid_keys = get_translation_keys(target_lang)
    if not valid_keys:
        print(f"Error: No se han configurado las llaves para '{target_lang}' en el .env", flush=True)
        return None


    type_desc_en = "title" if type_label == "TÍTULO" else "body"

    max_attempts = max(3, len(valid_keys))
    for attempt in range(max_attempts):
        api_key = None
        try:
            api_key = get_next_key(valid_keys, f"trans_{target_lang}")
            if not api_key:
                print(f"      [Groq Traducción] Todas las claves están agotadas para '{target_lang}'.", flush=True)
                break
            client = Groq(api_key=api_key)
            extra_instructions = ""
            if target_lang == "eu":
                extra_instructions = "\n5. CRITICAL: In Basque, the city name 'Vitoria' MUST ALWAYS be translated as 'Gasteiz'. If the text says 'Vitoria-Gasteiz', keep it as 'Vitoria-Gasteiz'. But if it says only 'Vitoria', translate it to 'Gasteiz'."

            system_prompt = f"""You are a professional bilingual translator specializing in {pair_desc} translation. Your task is to translate the {type_desc_en} of a news article from Spanish to {lang_name} with absolute precision and naturalness.

CRITICAL INSTRUCTIONS:
1. Respond ONLY with the translated text in {lang_name}.
2. DO NOT add any introductions, explanations, comments, or personal notes.
3. Keep proper names, exact numbers, places, streets, and dates intact.
4. Ensure the output is natural and fluent.{extra_instructions}"""

            user_content = text
            if context_title and type_label == "CUERPO":
                user_content = f"{title_context_label}: {context_title}\n\nSPANISH TEXT TO TRANSLATE:\n{text}"

            completion = client.chat.completions.create(
                model=model_name,
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_content}],
                temperature=0.2,
                extra_body={"reasoning_effort": "none"}
            )
            
            translated = completion.choices[0].message.content.strip()
            if translated:
                # Limpiar bloques de razonamiento <think>...</think> (defensa extra)
                translated = clean_thinking_tags(translated)
                # Quitar comillas innecesarias
                if translated.startswith('"') and translated.endswith('"'):
                    translated = translated[1:-1].strip()
                # Regla de euskera para Vitoria -> Gasteiz
                if target_lang == "eu":
                    translated = replace_vitoria_basque(translated)
                # Verificar la traducción con Mistral
                translated = verify_translation_with_mistral(
                    text, translated, target_lang, type_label
                )
                # Re-aplicar regla euskera tras verificación de Mistral
                if target_lang == "eu":
                    translated = replace_vitoria_basque(translated)
                return translated
        except Exception as e:
            if api_key and is_rate_limit_error(e):
                report_rate_limit_error(api_key, e)
                if attempt < max_attempts - 1:
                    print(f"      [Rate Limit Groq] Probando siguiente clave de traducción ({target_lang}) en rotación...", flush=True)
                    continue
                else:
                    sleep_time = 4
                    print(f"      [Rate Limit Groq] Claves en enfriamiento, esperando {sleep_time}s...", flush=True)
                    time.sleep(sleep_time)
            elif attempt < max_attempts - 1:
                time.sleep(1)
            else:
                print(f"Error al traducir a {target_lang} ({type_label}) con Groq ({model_name}): {e}", flush=True)
                
    return None


def translate_to_euskera(text, type_label, context_title=None):
    return translate_text(text, "eu", type_label, context_title)


def translate_to_polish(text, type_label, context_title=None):
    return translate_text(text, "pl", type_label, context_title)


def translate_to_french(text, type_label, context_title=None):
    return translate_text(text, "fr", type_label, context_title)


def translate_to_english(text, type_label, context_title=None):
    return translate_text(text, "en", type_label, context_title)


def translate_article(title, body, target_lang="eu"):
    """Traduce el artículo completo (título y cuerpo por fragmentos) al idioma destino."""
    lang_labels = {"eu": "euskera", "pl": "polaco", "fr": "francés", "en": "inglés"}
    lang_label = lang_labels.get(target_lang, target_lang)
    print(f"    - Iniciando traducción al {lang_label}...", flush=True)

    chunks = _split_body_chunks(body)

    # Primera vía: titular y primer fragmento en una sola llamada por idioma
    if chunks:
        combined = translate_title_and_body(title, chunks[0], target_lang)
        if combined:
            title_tr, first_body_tr = combined
            translated_chunks = [first_body_tr]
            for i, chunk in enumerate(chunks[1:], start=2):
                print(f"      - Traduciendo fragmento {i}/{len(chunks)}...", flush=True)
                tr_chunk = translate_text(chunk, target_lang, "CUERPO", context_title=title_tr)
                translated_chunks.append(tr_chunk or chunk)
                time.sleep(0.3)
            return title_tr, "\n\n".join(translated_chunks)
        print(f"      [Traducción combinada {target_lang}] Sin respuesta válida; usamos el método por partes.", flush=True)

    # Segunda vía: titular y cuerpo por separado como hasta ahora
    title_tr = translate_text(title, target_lang, "TÍTULO")

    if not title_tr:
        title_tr = title

    translated_chunks = []
    for i, chunk in enumerate(chunks):
        print(f"      - Traduciendo fragmento {i+1}/{len(chunks)}...", flush=True)
        tr_chunk = translate_text(chunk, target_lang, "CUERPO", context_title=title_tr)
        translated_chunks.append(tr_chunk or chunk)
        # Delay de cortesía entre fragmentos; el retry gestiona rate limits reales
        time.sleep(0.3)

    return title_tr, "\n\n".join(translated_chunks)


def translate_article_to_languages(title, body, target_langs=("eu", "pl", "fr", "en"), max_workers=4):
    """
    Traducimos un artículo a los idiomas indicados de forma concurrente.
    Aprovechamos que cada idioma dispone de su propio pool de API keys independiente.
    Devolvemos un diccionario con las traducciones: {lang: (title_tr, body_tr)}.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    valid_langs = [l for l in target_langs if l in {"eu", "pl", "fr", "en"}]
    if not valid_langs:
        return {}

    # Si solo hay un idioma, lo ejecutamos directamente sin abrir un pool
    if len(valid_langs) == 1:
        lang = valid_langs[0]
        t_tr, b_tr = translate_article(title, body, target_lang=lang)
        return {lang: (t_tr, b_tr)}

    results = {}
    workers = min(len(valid_langs), max_workers)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_lang = {
            executor.submit(translate_article, title, body, lang): lang
            for lang in valid_langs
        }
        for future in as_completed(future_to_lang):
            lang = future_to_lang[future]
            try:
                t_tr, b_tr = future.result()
                results[lang] = (t_tr, b_tr)
            except Exception as e:
                print(f"      [ERROR concurrente traduccion {lang}]: {e}", flush=True)
                results[lang] = (title, body)

    return results



