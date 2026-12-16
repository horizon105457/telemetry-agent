#!/bin/sh
set -eu
version=$(dpkg-parsechangelog -S Version)
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
for name in telemetry-agent telemetry-receiver; do
    package="$1/${name}_${version}_all.deb"
    test "$(dpkg-deb -f "$package" Package)" = "$name"
    test "$(dpkg-deb -f "$package" Version)" = "$version"
    test "$(dpkg-deb -f "$package" Architecture)" = all
    root="$stage/$name-root"
    dpkg-deb -R "$package" "$root"
    test -x "$root/usr/bin/$name"
    unit="lib/systemd/system/$name.service"
    test -s "$root/usr/$unit" || test -s "$root/$unit"
    test -s "$root/usr/share/doc/$name/copyright"
    grep -Fxq "/etc/$name/$name.conf" "$root/DEBIAN/conffiles"
    grep -Fq 'deb-systemd-helper' "$root/DEBIAN/postinst"
done
sh tests/package-hooks.sh "$1/telemetry-agent_${version}_all.deb"
python3 tests/two-agents.py "$stage"
