#!/bin/sh
# Check the integer bucket accumulation model independently of the runtime.
set -eu
cd "$(dirname "$0")"
lean=${LEAN:-lean}
"$lean" --version
[ "$("$lean" --short-version)" = 4.22.0 ] || { echo 'Expected Lean 4.22.0' >&2; exit 1; }
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
printf 'Source SHA-256: '; sha256sum BucketAccumulation.lean
echo 'lean --trust=0 -DwarningAsError=true -j 1 -o <temp>/BucketAccumulation.olean BucketAccumulation.lean'
"$lean" --trust=0 -DwarningAsError=true -j 1 -o "$out/BucketAccumulation.olean" BucketAccumulation.lean > "$out/axioms"
cat "$out/axioms"
diff -u expected-bucket-axioms.txt "$out/axioms"
test -s "$out/BucketAccumulation.olean"
echo 'Accepted: .olean created; three declarations match expected axiom audit.'
echo 'PASS (exit 0)'
