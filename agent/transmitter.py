from __future__ import annotations

import base64
import json
import logging
import os
import ssl
import threading
import time
import urllib.request
from typing import Dict, Optional


class HttpTransmitter:
    def __init__(self, hub_url: str, insecure_skip_verify: bool = False) -> None:
        self.hub_url = hub_url
        self._consecutive_failures = 0
        self._last_warn_ts = 0.0
        self._warn_interval_sec = 60.0
        self._timeout_sec = 3.0

        self.headers = {"Content-Type": "application/json"}
        auth_env = os.getenv("TELEMETRY_AUTH", "")
        if auth_env and ":" in auth_env:
            token = base64.b64encode(auth_env.encode("utf-8")).decode("ascii")
            self.headers["Authorization"] = f"Basic {token}"

        if insecure_skip_verify:
            self._ssl_context = ssl._create_unverified_context()
        else:
            self._ssl_context = ssl.create_default_context()

        if insecure_skip_verify:
            logging.error(
                "TLS certificate verification is disabled. This is insecure and should only be used in trusted development environments."
            )

    def start(self) -> None:
        self._condition = threading.Condition()
        self._pending = None
        self._stopping = False
        self._thread = threading.Thread(target=self._deliver, daemon=True)
        self._thread.start()

    def submit(self, payload: Dict) -> None:
        with self._condition:
            self._pending = payload
            self._condition.notify()

    def _deliver(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._pending is not None or self._stopping)
                if self._stopping:
                    return
                payload, self._pending = self._pending, None
            self.send(payload)

    def send(self, payload: Dict) -> bool:
        try:
            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(self.hub_url, data=body, headers=self.headers, method="POST")
            with urllib.request.urlopen(req, timeout=self._timeout_sec, context=self._ssl_context) as resp:
                status_code = getattr(resp, "status", 200)
                if status_code >= 400:
                    raise RuntimeError(f"hub returned HTTP {status_code}")
            self._consecutive_failures = 0
            return True
        except Exception as exc:
            self._consecutive_failures += 1
            now = time.monotonic()
            should_log = self._consecutive_failures < 10 or (now - self._last_warn_ts) >= self._warn_interval_sec
            if should_log:
                logging.warning("send telemetry failed: %s", exc)
                self._last_warn_ts = now
            return False

    def close(self) -> None:
        with self._condition:
            self._stopping = True
            self._condition.notify()
        self._thread.join(timeout=self._timeout_sec + 1)
