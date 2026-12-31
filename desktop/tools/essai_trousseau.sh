#!/usr/bin/env bash
# Clé du PC sous Linux, avec un vrai trousseau GNOME puis sans aucun, dans des sessions à part : tools/essai_trousseau.sh
set -euo pipefail
cd "$(dirname "$0")/.."
passwd=$(mktemp); trap 'rm -f "$passwd"' EXIT
printf 'root:x:0:0::/root:/bin/sh\nessai:x:%s:%s::/tmp/h:/bin/sh\n' "$(id -u)" "$(id -g)" > "$passwd"; chmod 644 "$passwd"
DK_IMAGE=blinkercode-linux-build DK_ARGS="-v $passwd:/etc/passwd:ro -e CARGO_TARGET_DIR=/work/target/linux" tools/dk sh -ec '
  cargo test --locked -q -p blinkercode-core --no-run
  export HOME=/tmp/h XDG_RUNTIME_DIR=/tmp/run; mkdir -p $HOME; mkdir -m 700 $XDG_RUNTIME_DIR
  export CARGO_HOME=/cache/cargo
  dbus-run-session -- sh -ec "printf essai | gnome-keyring-daemon --unlock --components=secrets >/dev/null 2>&1; sleep 1; cargo test --locked -q -p blinkercode-core identity::keyring::tests::real_keyring -- --ignored --exact"
  # Sans service de trousseau : le bus de la session, et rien d autre
  printf "<!DOCTYPE busconfig PUBLIC \"-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN\" \"http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd\"><busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context=\"default\"><allow send_destination=\"*\" eavesdrop=\"true\"/><allow eavesdrop=\"true\"/><allow own=\"*\"/></policy></busconfig>" > /tmp/vide.conf
  dbus-run-session --config-file=/tmp/vide.conf -- cargo test --locked -q -p blinkercode-core identity::keyring::tests::no_keyring -- --ignored --exact
  DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/absent cargo test --locked -q -p blinkercode-core identity::keyring::tests::no_keyring -- --ignored --exact'
