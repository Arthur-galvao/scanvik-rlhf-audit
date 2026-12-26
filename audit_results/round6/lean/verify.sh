#!/bin/sh
# Reproduce the standalone proof without modifying the source tree.
set -eu
cd "$(dirname "$0")"
here=$(pwd)
root=$(cd ../../.. && pwd)
src=audit_results/round4/math/SimilarityStability.lean
lean=${LEAN:-lean}
"$lean" --version
[ "$("$lean" --short-version)" = 4.22.0 ] || { echo 'Expected Lean 4.22.0' >&2; exit 1; }
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
cd "$root"
printf 'Source SHA-256: '; sha256sum "$src"
echo 'lean --trust=0 -DwarningAsError=true -j 1 -o <temp>/SimilarityStability.olean audit_results/round4/math/SimilarityStability.lean'
"$lean" --trust=0 -DwarningAsError=true -j 1 -o "$out/SimilarityStability.olean" "$src" > "$out/axioms"
cat "$out/axioms"
diff -u "$here/expected-axioms.txt" "$out/axioms"
test -s "$out/SimilarityStability.olean"
echo 'Accepted: .olean created; six declarations match expected axiom audit.'
# The theorem at the exact margin predicts a tie. A false claim of strict order must fail.
if printf '%s\n' 'example : (1 : Nat) < 1 := by decide' | "$lean" --stdin --trust=0 -DwarningAsError=true > "$out/negative" 2>&1; then
    echo 'ERROR: false inequality accepted' >&2; exit 1
fi
grep -F 'is false' "$out/negative" > /dev/null
echo 'Negative control rejected: 1 < 1.'
echo 'PASS (exit 0)'
