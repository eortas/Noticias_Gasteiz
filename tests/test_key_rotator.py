import time
import unittest
from scraper.key_rotator import (
    get_next_key,
    is_key_cooling,
    report_key_rate_limited,
    report_rate_limit_error,
)
from scraper.analyze_sentiment import translate_article_to_languages


class FakeRateLimitError(Exception):
    """Reproducimos el formato de error 429 que devuelve Groq."""

    def __init__(self, message, status_code=429):
        super().__init__(message)
        self.message = message
        self.status_code = status_code

class TestKeyRotator(unittest.TestCase):
    def test_round_robin_rotation(self):
        keys = ["k1", "k2", "k3"]
        pool = f"test_pool_{time.time()}"
        
        # Comprobamos que rota en orden
        selected1 = get_next_key(keys, pool)
        selected2 = get_next_key(keys, pool)
        selected3 = get_next_key(keys, pool)
        selected4 = get_next_key(keys, pool)
        
        self.assertEqual(selected1, "k1")
        self.assertEqual(selected2, "k2")
        self.assertEqual(selected3, "k3")
        self.assertEqual(selected4, "k1")

    def test_cooldown_avoids_rate_limited_keys(self):
        keys = ["key_a", "key_b", "key_c"]
        pool = f"test_cooldown_{time.time()}"
        
        # Marcamos key_a con rate limit
        report_key_rate_limited("key_a", cooldown_seconds=10)
        self.assertTrue(is_key_cooling("key_a"))
        
        # Al pedir claves, solo debe devolver key_b y key_c
        picked = [get_next_key(keys, pool) for _ in range(4)]
        self.assertNotIn("key_a", picked)
        self.assertTrue(all(k in ["key_b", "key_c"] for k in picked))

    def test_empty_keys_returns_none(self):
        self.assertIsNone(get_next_key([], "test_empty"))
        self.assertIsNone(get_next_key([None, ""], "test_empty"))

    def test_translate_article_to_languages_handles_empty(self):
        res = translate_article_to_languages("Título", "Cuerpo", target_langs=[])
        self.assertEqual(res, {})

    def test_parse_duration_reads_groq_reset_formats(self):
        from scraper.key_rotator import _parse_duration

        self.assertAlmostEqual(_parse_duration("1h2m3.4s"), 3723.4)
        self.assertAlmostEqual(_parse_duration("7m12.599s"), 432.599)
        self.assertAlmostEqual(_parse_duration("2.5s"), 2.5)
        self.assertAlmostEqual(_parse_duration("150ms"), 0.15)

    def test_daily_quota_marks_key_unavailable_for_the_run(self):
        error = FakeRateLimitError(
            "Rate limit reached for model `qwen/qwen3.8-27b` on requests per day "
            "(RPD): Limit 1000, Used 1000, Requested 1. Please try again in 2h3m4s."
        )
        applied = report_rate_limit_error("daily_key_test", error)
        self.assertGreaterEqual(applied, 600)
        self.assertTrue(is_key_cooling("daily_key_test"))
        # Al quedar lejos el reset, el pool no ofrece la clave y dejamos de insistir
        self.assertIsNone(get_next_key(["daily_key_test"], "daily_pool_test"))

    def test_minute_limit_keeps_key_usable(self):
        error = FakeRateLimitError(
            "Rate limit reached for model `qwen/qwen3.8-27b` on requests per minute "
            "(RPM): Limit 30, Used 30, Requested 1. Please try again in 2.5s."
        )
        applied = report_rate_limit_error("minute_key_test", error)
        self.assertLess(applied, 10)
        self.assertEqual(get_next_key(["minute_key_test"], "minute_pool_test"), "minute_key_test")

if __name__ == '__main__':
    unittest.main()
