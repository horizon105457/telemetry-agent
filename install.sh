#!/bin/sh
# Install the agent payload into the supplied package root.
set -eu
source_dir=$1
destination=$2
install -d "$destination/usr/lib/telemetry-agent/agent/platform"
install -m 0644 "$source_dir"/agent/*.py "$destination/usr/lib/telemetry-agent/agent/"
install -m 0644 "$source_dir"/agent/platform/*.py "$destination/usr/lib/telemetry-agent/agent/platform/"
install -D -m 0644 "$source_dir/telemetry-agent.conf" "$destination/etc/telemetry-agent/telemetry-agent.conf"
if [ "${3:-}" != --debhelper ]; then
    install -D -m 0644 "$source_dir/telemetry-agent.service" "$destination/usr/lib/systemd/system/telemetry-agent.service"
fi
install -D -m 0644 "$source_dir/LICENSE" "$destination/usr/share/doc/telemetry-agent/copyright"
install -D -m 0644 "$source_dir/README.md" "$destination/usr/share/doc/telemetry-agent/README.md"
install -D -m 0755 "$source_dir/telemetry-agent" "$destination/usr/bin/telemetry-agent"
