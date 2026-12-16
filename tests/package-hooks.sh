#!/bin/sh
# Exercise real debhelper hooks without installing the package or running systemd.
set -eu
[ "$#" = 1 ]
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
root=$stage/deb
dpkg-deb -R "$1" "$root"
grep -qx '/etc/telemetry-agent/telemetry-agent.conf' "$root/DEBIAN/conffiles"
mkdir "$stage/bin"
cat > "$stage/bin/deb-systemd-helper" <<'HELPER'
#!/bin/sh
[ "$1" != --quiet ] || shift
[ "$2" = telemetry-agent.service ] || exit 2
printf '%s\n' "$1" >> "$EVENTS"
[ "$1" != was-enabled ] || [ "$WAS_ENABLED" = yes ]
HELPER
cat > "$stage/bin/service-action" <<'HELPER'
#!/bin/sh
printf '%s\n' runtime-action >> "$EVENTS"
exit 2
HELPER
chmod +x "$stage/bin/"*
for name in deb-systemd-invoke systemctl invoke-rc.d; do
    ln -s service-action "$stage/bin/$name"
done
export PATH="$stage/bin:$PATH" EVENTS="$stage/events"
export DPKG_ROOT="$root" DPKG_MAINTSCRIPT_NAME=postinst DPKG_MAINTSCRIPT_PACKAGE=telemetry-agent DPKG_MAINTSCRIPT_ARCH=all
postinst="$root/DEBIAN/postinst"

WAS_ENABLED=yes sh "$postinst" configure
printf 'unmask\nwas-enabled\nenable\n' > "$stage/expected"
cmp "$EVENTS" "$stage/expected"

: > "$EVENTS"
WAS_ENABLED=no sh "$postinst" configure 0.1+r1
printf 'unmask\nwas-enabled\nupdate-state\n' > "$stage/expected"
cmp "$EVENTS" "$stage/expected"
# The conffile migration also generates prerm on older debhelper.
if [ -f "$root/DEBIAN/prerm" ]; then
    if grep -Eq 'deb-systemd-invoke|systemctl|invoke-rc.d' "$root/DEBIAN/prerm"; then
        exit 1
    fi
fi
printf '%s\n' 'PASS: conffile, fresh enable, disabled upgrade preservation, no service action'
