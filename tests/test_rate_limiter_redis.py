import os
import tempfile
import unittest
from unittest.mock import patch

from redis import Redis

from backend.server import LoginRateLimiter, PondIQApp, RateLimitUnavailable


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

    def test_failed_login_state_is_shared_across_limiter_instances(self):
        allowed, retry = self.limiter.check("198.51.100.10", "operator")
        self.assertTrue(allowed)
        self.assertEqual(retry, 0)

        self.limiter.record_failure("198.51.100.10", "operator")
        second_process = LoginRateLimiter(
            window_seconds=60,
            ip_limit=2,
            identity_limit=1,
            redis_client=self.redis,
        )
        allowed, retry = second_process.check("198.51.100.10", "operator")
        self.assertFalse(allowed)
        self.assertGreater(retry, 0)

    def test_success_clears_identity_bucket_but_not_ip_bucket(self):
        self.limiter.record_failure("198.51.100.11", "operator")
        self.limiter.clear_identity("198.51.100.11", "operator")
        allowed, _ = self.limiter.check("198.51.100.11", "operator")
        self.assertTrue(allowed)

        self.limiter.record_failure("198.51.100.11", "another-user")
        allowed, retry = self.limiter.check("198.51.100.11", "operator")
        self.assertFalse(allowed)
        self.assertGreater(retry, 0)

    def test_redis_backend_failure_raises_closed_error(self):
        class BrokenRedis:
            def eval(self, *_args):
                raise ConnectionError("redis unavailable")

        limiter = LoginRateLimiter(redis_client=BrokenRedis())
        with self.assertRaises(RateLimitUnavailable):
            limiter.check("198.51.100.12", "operator")

    def test_production_startup_requires_shared_rate_limit_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"PONDIQ_ENV": "production"}, clear=True):
                with self.assertRaisesRegex(RuntimeError, "PONDIQ_REDIS_URL is required"):
                    PondIQApp(db_path=os.path.join(directory, "production.db"), seed=False)


if __name__ == "__main__":
    unittest.main()
