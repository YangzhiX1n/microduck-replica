#!/bin/sh
# Stage control.69 changes in a private scratch directory. No build or device access.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "${1:?pass the control.69 source directory}" && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/3w-j6.XXXXXXXX")
echo "$tmp/src"
mkdir "$tmp/src"
for file in "$src"/* "$src"/.cargo; do
    case "${file##*/}" in target) continue;; esac
    cp -R "$file" "$tmp/src/"
done
cd "$tmp/src"
python3 - <<'PY'
import hashlib
from pathlib import Path
for name, digest in {
    'padd/src/feetech/main.rs':'d951dbad17e8fe2f3eef4c2b43702e85c866aef14747864eb8359f64f3eab973',
    'padd/src/feetech/keymap.rs':'a269bf8f78bfb5f2489971e0a4c9091f4c2b9445de44c9aaeb32104598f22fa1',
    'robotd/src/control.rs':'d6946f7724c1dafbc431629fd48726b93e26bb8008468df0e8076161c0f7f99e',
    'robotd/src/main.rs':'7fd597ec54215cce20aeef21cc181ce9ffe7aff6172b45847d6f8b64f855dd7d'
}.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=digest:
        raise SystemExit('unexpected control.69 source: '+name)
PY
for p in padd/keymap padd/right-stick padd/limits pick/pick; do
    patch -s -F0 -p1 < "$here/$p.patch"
done
cp "$here/padd/3w.json" padd/src/feetech/3w.json
cat "$here/pick/loop_test.rs" >> robotd/src/feetech_recovery_tests.rs
python3 -B "$here/j6/prepare.py" "$tmp/src/tof/vendor"
