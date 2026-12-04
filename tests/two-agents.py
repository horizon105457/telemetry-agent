"""Exercise two extracted package roots on ephemeral loopback ports."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from urllib.error import URLError

stage = Path(sys.argv[1]).resolve()
sockets = [socket.socket() for _ in range(3)]
for sock in sockets:
    sock.bind(("127.0.0.1", 0))
ports = [sock.getsockname()[1] for sock in sockets]
for sock in sockets:
    sock.close()
urls = [f"http://127.0.0.1:{p}" for p in ports]
processes = {}


def start(index):
    if index == 0:
        command = [stage / "telemetry-receiver-root/usr/bin/telemetry-receiver",
                   "--port", str(ports[0])]
        cwd = stage
    else:
        cwd = stage / "telemetry-agent-root/usr/lib/telemetry-agent"
        command = ["/usr/bin/python3", "-B", "-m", "agent.main", "--iface", "lo",
                   "--host-alias", f"device-{index}", "--interval", "1",
                   "--local-bind-port", str(ports[index]), "--hub-url", urls[0] + "/telemetry"]
    processes[index] = subprocess.Popen(command, cwd=cwd, env={"PATH": os.defpath},
                                       stderr=subprocess.DEVNULL)


def stop(index):
    proc = processes[index]
    proc.terminate()
    proc.wait(timeout=10)
    del processes[index]


def get(index, path):
    with urlopen(urls[index] + path, timeout=1) as response:
        return json.load(response)


def until(check, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            value = check()
            if value:
                return value
        except URLError:
            pass
        time.sleep(0.1)
    raise AssertionError("timed out waiting for " + str(check))


def states():
    return [r["connection_state"] for r in get(0, "/api/devices")]


def raw(i):
    return get(0, f"/api/raw/device-{i}")["sample"]


try:
    for i in range(3):
        start(i)
    until(lambda: states() == ["online", "online"])
    for i in (1, 2):
        assert raw(i)["host"] == f"device-{i}" and raw(i)["metrics"]
    print("PASS two independent agents registered and individually queryable", flush=True)
    stop(2)
    previous = raw(2)
    until(lambda: states() == ["online", "offline"], timeout=25)
    assert raw(2) == previous
    start(2)
    until(lambda: states() == ["online", "online"] and raw(2)["timestamp"] > previous["timestamp"])
    print("PASS default 20s offline threshold, retained sample, same identity recovery", flush=True)
    stop(0)
    samples = {i: [] for i in (1, 2)}
    deadline = time.monotonic() + 5.5
    while time.monotonic() < deadline:
        for i, series in samples.items():
            stamp = get(i, "/metrics")["timestamp"]
            if not series or series[-1][1] != stamp:
                series.append((time.monotonic(), stamp))
        time.sleep(0.1)
    for i, series in samples.items():
        gaps = [b[0] - a[0] for a, b in zip(series, series[1:])]
        assert len(series) >= 5 and max(gaps) < 1.6
        assert all(b[1] > a[1] for a, b in zip(series, series[1:]))
        print(f"PASS device-{i} receiver down: {len(series)} snapshots, max observed gap {max(gaps):.2f}s")
    start(0)
    until(lambda: states() == ["online", "online"])
    for i in (1, 2):
        assert raw(i)["timestamp"] >= samples[i][-1][1]
    print("PASS receiver restarted, both agents reported current samples")
finally:
    for i in list(processes):
        stop(i)
