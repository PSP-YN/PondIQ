import os
import tempfile
import unittest
from unittest.mock import patch

from redis import Redis

from backend.server import LoginRateLimiter, PondIQApp, RateLimitUnavailable


class TestLoginRateLimiterReadiness(unittest.TestCase):
    def test_ping_only_backend_is_not_ready_when_lua_scripts_are_denied(self):
        class PingOnlyRedis:
            def __init__(self):
                self.deleted_keys = ()

            def ping(self):
                return True

            def eval(self, *_args):
                raise PermissionError("NOPERM EVAL is not permitted")

            def delete(self, *keys):
                self.deleted_keys = keys
                return 0

        redis = PingOnlyRedis()
        limiter = LoginRateLimiter(redis_client=redis)

        with self.assertRaises(RateLimitUnavailable):
            limiter.ready()

        self.assertEqual(len(redis.deleted_keys), 2)
        self.assertTrue(all(key.startswith("pondiq:login:") for key in redis.deleted_keys))


class TestRedisLoginRateLimiter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url = os.environ.get("PONDIQ_TEST_REDIS_URL")
        if not url:
            raise unittest.SkipTest("PONDIQ_TEST_REDIS_URL is not configured")
        cls.redis = Redis.from_url(url, decode_responses=True, socket_connect_timeout=2)
        cls.redis.ping()

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "redis"):
            cls.redis.close()

    def setUp(self):
        self.redis.flushdb()
        self.limiter = LoginRateLimiter(
            window_seconds=60,
            ip_limit=2,
            identity_limit=1,
            redis_client=self.redis,
        )

    def test_readiness_executes_atomic_reserve_and_clear_scripts_without_leaving_keys(self):
        self.assertEqual(self.redis.dbsize(), 0)
        limiter = LoginRateLimiter(redis_client=self.redis)

        self.assertTrue(limiter.ready())

        self.assertEqual(self.redis.dbsize(), 0)

    def test_failed_login_state_is_shared_across_limiter_instances(self):
        allowed, retry, reservation = self.limiter.check("198.51.100.10", "operator")
        self.assertTrue(allowed)
        self.assertEqual(retry, 0)
        self.assertTrue(reservation)

        second_process = LoginRateLimiter(
            window_seconds=60,
            ip_limit=2,
            identity_limit=1,
            redis_client=self.redis,
        )
        allowed, retry, reservation = second_process.check("198.51.100.10", "operator")
        self.assertFalse(allowed)
        self.assertIsNone(reservation)
        self.assertGreater(retry, 0)

    def test_success_clears_identity_bucket_but_not_prior_ip_failures(self):
        limiter = LoginRateLimiter(
            window_seconds=60,
            ip_limit=2,
            identity_limit=2,
            redis_client=self.redis,
        )
        allowed, _, failed_reservation = limiter.check("198.51.100.11", "operator")
        self.assertTrue(allowed)
        allowed, _, success_reservation = limiter.check("198.51.100.11", "operator")
        self.assertTrue(allowed)
        limiter.clear_identity("198.51.100.11", "operator", success_reservation)

        allowed, _, another_failure = limiter.check("198.51.100.11", "another-user")
        self.assertTrue(allowed)
        self.assertTrue(another_failure)
        allowed, retry, reservation = limiter.check("198.51.100.11", "operator")
        self.assertFalse(allowed)
        self.assertIsNone(reservation)
        self.assertGreater(retry, 0)
        self.assertTrue(failed_reservation)

    def test_atomic_reservations_enforce_limits_under_concurrency(self):
        from concurrent.futures import ThreadPoolExecutor

        limiter = LoginRateLimiter(
            window_seconds=60,
            ip_limit=1,
            identity_limit=1,
            redis_client=self.redis,
        )
        with ThreadPoolExecutor(max_workers=12) as executor:
            results = list(executor.map(
                lambda _index: limiter.check("198.51.100.12", "operator"),
                range(24),
            ))
        self.assertEqual(sum(1 for allowed, _retry, _reservation in results if allowed), 1)

    def test_redis_backend_failure_raises_closed_error(self):
        class BrokenRedis:
            def eval(self, *_args):
                raise ConnectionError("redis unavailable")

        limiter = LoginRateLimiter(redis_client=BrokenRedis())
        with self.assertRaises(RateLimitUnavailable):
            limiter.check("198.51.100.13", "operator")

    def test_production_startup_requires_shared_rate_limit_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"PONDIQ_ENV": "production"}, clear=True):
                with self.assertRaisesRegex(RuntimeError, "PONDIQ_REDIS_URL is required"):
                    PondIQApp(db_path=os.path.join(directory, "production.db"), seed=False)


if __name__ == "__main__":
    unittest.main()
