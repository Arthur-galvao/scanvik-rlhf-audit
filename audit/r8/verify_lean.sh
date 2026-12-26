#!/usr/bin/env bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
lean=${LEAN:-lean}
"$lean" --version
work=$(mktemp -d)
trap 'rm -f "$work"/*.lean "$work"/*.out "$work"/*.olean; rmdir "$work"' EXIT
for name in StableTopK LexicalProjection; do
  "$lean" --trust=0 -DwarningAsError=true "$here/$name.lean" > "$work/$name.out"
  cat "$work/$name.out"
done
python - "$work" <<'PY'
import pathlib,re,sys
p=pathlib.Path(sys.argv[1])
expected={"take_ins_take","bounded_eq_prefix","full_constant","ties_keep_earliest",
          "gap_iff_interval","index_correct","hit_count_correct"}
seen=set()
for f in p.glob("*.out"):
    for line in f.read_text().splitlines():
        m=re.fullmatch(r"'Scanvik\.R8\.(?:Lex\.)?([a-z_]+)' depends on axioms: \[([^\]]+)\]", line)
        assert m is not None, line
        assert set(m[2].split(", ")) <= {"propext","Classical.choice","Quot.sound"}, line
        seen.add(m[1])
assert seen == expected, (seen, expected)
print(f"Axiom audit: checked {len(seen)} theorem reports; core allowlist only")
PY
for name in StableTopK LexicalProjection; do
  case "$name" in
    StableTopK) sed 's/x.2 ≥ y.2/x.2 > y.2/g' "$here/$name.lean" > "$work/$name.lean";;
    LexicalProjection) sed 's/n ≤ t.length + 6/n < t.length + 6/' "$here/$name.lean" > "$work/$name.lean";;
  esac
  if "$lean" --trust=0 -DwarningAsError=true "$work/$name.lean" > "$work/$name.out" 2>&1; then
    printf 'ERROR: mutation unexpectedly passed: %s\n' "$name"; exit 1
  fi
  grep -q 'error:' "$work/$name.out"
  printf 'Mutation rejected: %s (%s)\n' "$name" "$(grep -m1 'error:' "$work/$name.out" | sed -E 's@^.*/([^/]+\.lean:)@\1@')"
done
