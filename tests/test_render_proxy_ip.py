"""Client IP extraction tests for the Render deployment profile."""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from starlette.requests import Request

from backend.asgi import _client_ip


def make_request(headers: dict[str, str], client=("10.0.0.1", 12345)) -> Request:
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()],
            "client": client,
            "server": ("pondiq-api.onrender.com", 443),
        }
    )


class TestRenderClientIp(unittest.TestCase):
    def test_uses_render_edge_overwritten_header_not_caller_xff(self):
        request = make_request(
            {
                "CF-Connecting-IP": "198.51.100.17",
                "X-Forwarded-For": "203.0.113.99",
            }
        )
        app = SimpleNamespace(trusted_proxy_networks=())
        with patch.dict(os.environ, {"PONDIQ_TRUST_RENDER_CLIENT_IP": "true"}):
            self.assertEqual(_client_ip(request, app), "198.51.100.17")

    def test_invalid_render_header_falls_back_to_socket_peer(self):
        request = make_request({"CF-Connecting-IP": "not-an-ip"})
        app = SimpleNamespace(trusted_proxy_networks=())
        with patch.dict(os.environ, {"PONDIQ_TRUST_RENDER_CLIENT_IP": "true"}):
            self.assertEqual(_client_ip(request, app), "10.0.0.1")

    def test_render_header_is_ignored_when_platform_flag_is_off(self):
        request = make_request({"CF-Connecting-IP": "198.51.100.17"})
        app = SimpleNamespace(trusted_proxy_networks=())
        with patch.dict(os.environ, {"PONDIQ_TRUST_RENDER_CLIENT_IP": "false"}):
            self.assertEqual(_client_ip(request, app), "10.0.0.1")


if __name__ == "__main__":
    unittest.main()
