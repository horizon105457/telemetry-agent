#!/usr/bin/python3
"""Latest-snapshot HTTP receiver for telemetry schema 1.5."""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
import time
from urllib.parse import unquote, urlsplit


class Devices:
    def __init__(self, offline, forget):
        self.offline = offline
        self.forget = forget
        self.lock = threading.Lock()
        self.records = {}

    def receive(self, sample):
        with self.lock:
            self.records[sample["host"]] = (sample, time.monotonic(), datetime.now(timezone.utc).isoformat())

    def query(self, host=None):
        with self.lock:
            now = time.monotonic()
            result = []
            for name, (sample, received, seen) in list(self.records.items()):
                age = now - received
                if age >= self.forget:
                    del self.records[name]
                    continue
                if host is not None and name != host:
                    continue
                record = {"host": name, "last_seen": seen, "age_seconds": int(age),
                          "connection_state": "offline" if age >= self.offline else "online"}
                if host is not None:
                    record["sample"] = sample
                    return record
                record["sample_status"] = sample.get("status")
                result.append(record)
            if host is None:
                return sorted(result, key=lambda item: item["host"])

    def expire(self):
        with self.lock:
            cutoff = time.monotonic() - self.forget
            for name in [name for name, (_, received, _) in self.records.items() if received <= cutoff]:
                del self.records[name]


class Receiver(ThreadingHTTPServer):
    def __init__(self, address, devices):
        self.devices = devices
        self.next_expiry = 0
        super().__init__(address, Handler)

    def service_actions(self):
        now = time.monotonic()
        if now >= self.next_expiry:
            self.devices.expire()
            self.next_expiry = now + min(60, self.devices.forget)


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data):
        body = json.dumps(data, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            return self.reply(200, {"status": "up"})
        if path == "/api/devices":
            return self.reply(200, self.server.devices.query())
        if path.startswith("/api/raw/"):
            record = self.server.devices.query(unquote(path[len("/api/raw/"):]))
            if record is not None:
                return self.reply(200, record)
        self.reply(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/telemetry":
            return self.reply(404, {"error": "not_found"})
        try:
            size = int(self.headers.get("Content-Length", ""))
            if size > 65536:
                return self.reply(413, {"error": "payload_too_large"})
            if size <= 0:
                raise ValueError()
            self.connection.settimeout(5)
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError()
            sample = json.loads(body)
            # Reject non-finite numbers anywhere, including numeric overflow in metrics.
            json.dumps(sample, allow_nan=False)
            if not isinstance(sample, dict) or not isinstance(sample.get("schema_version"), str):
                raise ValueError()
            if sample["schema_version"] != "1.5":
                return self.reply(422, {"error": "unsupported_version"})
            if not isinstance(sample.get("host"), str) or not sample["host"].strip():
                raise ValueError()
            if type(sample.get("timestamp")) not in (float, int) or not isinstance(sample.get("metrics"), dict):
                raise ValueError()
        except (ValueError, RecursionError, TimeoutError):
            return self.reply(400, {"error": "invalid_sample"})
        self.server.devices.receive(sample)
        self.reply(200, {"status": "ok"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind-host", default=os.getenv("TELEMETRY_BIND_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=os.getenv("TELEMETRY_BIND_PORT", "9100"))
    parser.add_argument("--offline-after", type=int, default=os.getenv("TELEMETRY_OFFLINE_AFTER", "20"))
    parser.add_argument("--forget-after", type=int, default=os.getenv("TELEMETRY_FORGET_AFTER", "86400"))
    args = parser.parse_args()
    if not 0 < args.offline_after < args.forget_after:
        parser.error("require 0 < offline-after < forget-after")
    devices = Devices(args.offline_after, args.forget_after)
    with Receiver((args.bind_host, args.port), devices) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
