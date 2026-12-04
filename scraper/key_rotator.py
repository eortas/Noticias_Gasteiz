import os
import re
import threading
import time

# Candado para garantizar que la rotación y el registro de enfriamiento sean seguros entre hilos
_lock = threading.Lock()

# Diccionario para almacenar el índice actual de cada pool de llaves
_key_indices = {}

# Diccionario para almacenar el tiempo límite de enfriamiento de claves con rate limit
_key_cooldowns = {}

# Enfriamiento corto por defecto cuando la API no concreta cuánto esperar
SOFT_COOLDOWN_SECONDS = 25

# Consideramos que una clave está agotada por cupo diario si el aviso supera este umbral
DAILY_WAIT_THRESHOLD_SECONDS = 600

# Nunca bloqueamos una clave más de un día completo
MAX_COOLDOWN_SECONDS = 24 * 3600

# Si todas las claves tardan más que esto en refrescarse, dejamos de insistir en la misma ejecución
MAX_WAIT_SECONDS = 90

_DURATION_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ms|h|hours?|hrs?|m|mins?|minutes?|s|secs?|seconds?)", re.IGNORECASE)


def _parse_duration(value):
    """Convierte valores tipo '7m12.5s', '1h2m', '2.5s' o '150ms' a segundos."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if text.isdigit() or re.fullmatch(r"\d+(?:[.,]\d+)?", text):
        return float(text.replace(",", "."))
    total = 0.0
    found = False
    for amount, unit in _DURATION_RE.findall(text):
        number = float(amount.replace(",", "."))
        found = True
        if unit == "ms":
            total += number / 1000.0
        elif unit.startswith("h"):
            total += number * 3600
        elif unit.startswith("m") and not unit.startswith("ms"):
            total += number * 60
        else:
            total += number
    return total if found else None


def _error_message(error):
    """Extrae el mensaje legible de un error del SDK de Groq o Mistral."""
    message = getattr(error, "message", None)
    if message:
        return str(message)
    return str(error)


def _error_headers(error):
    """Devuelve las cabeceras HTTP del error cuando el SDK las expone."""
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None)
    if headers:
        return headers
    return {}


def is_rate_limit_error(error):
    """Comprobamos si un error corresponde a un 429 de cuota o de peticiones."""
    if getattr(error, "status_code", None) == 429:
        return True
    text = _error_message(error).lower()
    return (
        "429" in text
        or "rate limit" in text
        or "rate_limit_exceeded" in text
        or "too many requests" in text
    )


def _is_daily_limit(error):
    """Detectamos los avisos de cupo diario (RPD/TPD) frente a los de ritmo por minuto."""
    text = _error_message(error).lower()
    return any(token in text for token in ("per day", "rpd", "tpd", "daily", "por día", "por dia"))


def _seconds_until_reset(error):
    """Obtenemos cuánto falta para que la API vuelva a aceptar peticiones."""
    headers = _error_headers(error)
    for name in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
        seconds = _parse_duration(headers.get(name))
        if seconds is not None:
            return seconds

    return _message_retry_after(error)


def _message_retry_after(error):
    """Leemos el 'try again in ...' que incluye la API en el mensaje de error."""
    match = re.search(r"try again in\s+([0-9hms\.,\s]+)", _error_message(error), re.IGNORECASE)
    if match:
        return _parse_duration(match.group(1))
    return None


def report_key_rate_limited(api_key, cooldown_seconds=SOFT_COOLDOWN_SECONDS):
    """
    Registramos que una clave ha recibido un 429.
    La mantenemos en enfriamiento durante los segundos indicados para evitar reintentos inútiles.
    """
    if not api_key:
        return
    seconds = max(1.0, min(float(cooldown_seconds), MAX_COOLDOWN_SECONDS))
    with _lock:
        _key_cooldowns[api_key] = time.time() + seconds


def report_rate_limit_error(api_key, error, default_cooldown=SOFT_COOLDOWN_SECONDS):
    """
    Marcamos una clave como limitada leyendo el tiempo de espera que anuncia la API.
    Si el aviso es de cupo diario (RPD/TPD), la dejamos fuera hasta que se renueve.
    Devolvemos el enfriamiento aplicado en segundos para poder registrarlo.
    """
    if not api_key:
        return 0.0

    if _is_daily_limit(error):
        # Las cuotas diarias tardan horas: evitamos reintentos durante toda la ejecución
        wait = max(_seconds_until_reset(error) or 0.0, DAILY_WAIT_THRESHOLD_SECONDS)
    else:
        # Los límites por minuto se recuperan enseguida; no bloqueamos la clave más de dos minutos
        wait = min(_message_retry_after(error) or default_cooldown, 120.0)
        wait = max(wait, 1.0)

    report_key_rate_limited(api_key, wait)
    return min(float(wait), MAX_COOLDOWN_SECONDS)


def is_key_cooling(api_key):
    """Comprobamos si una clave está actualmente en periodo de enfriamiento."""
    if not api_key:
        return False
    with _lock:
        expire_time = _key_cooldowns.get(api_key, 0)
        return time.time() < expire_time


def get_next_key(keys_list, pool_name="default", max_wait=MAX_WAIT_SECONDS):
    """
    Obtenemos la siguiente API key disponible de la lista.
    Priorizamos claves que no estén en enfriamiento por rate limit.
    Si todas están en enfriamiento, solo devolvemos una cuando su espera es corta;
    si el cupo diario está agotado en todo el pool, devolvemos None para no perder minutos reintentando.
    """
    valid_keys = [k for k in keys_list if k]
    if not valid_keys:
        return None

    now = time.time()
    with _lock:
        # Filtramos claves que ya superaron su periodo de enfriamiento
        active_keys = [k for k in valid_keys if _key_cooldowns.get(k, 0) <= now]

        # Si tenemos claves listas sin rate limit, rotamos entre ellas
        if active_keys:
            idx = _key_indices.get(pool_name, 0)
            selected_key = active_keys[idx % len(active_keys)]
            _key_indices[pool_name] = (idx + 1) % len(active_keys)
            return selected_key

        # Si todas las claves están en enfriamiento, elegimos la que expire antes
        best_key = min(valid_keys, key=lambda k: _key_cooldowns.get(k, 0))
        if _key_cooldowns.get(best_key, 0) - now > max_wait:
            return None
        return best_key


def seconds_until_next_key(keys_list):
    """Indicamos cuánto falta para que alguna clave del pool vuelva a estar disponible."""
    valid_keys = [k for k in keys_list if k]
    if not valid_keys:
        return 0
    now = time.time()
    with _lock:
        remaining = [
            max(0.0, _key_cooldowns.get(k, 0) - now)
            for k in valid_keys
        ]
    return min(remaining)


def reset_rotator_state():
    """Limpiamos el estado en memoria (útil en pruebas y ejecuciones manuales)."""
    with _lock:
        _key_indices.clear()
        _key_cooldowns.clear()
