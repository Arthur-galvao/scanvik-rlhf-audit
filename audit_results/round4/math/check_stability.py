"""SMT induction obligations and finite correspondence to real Python scoring.

Run from repository root with PYTHONPATH=. and normal project dependencies plus z3-solver installed.
Runs offline against integer vectors and fixed reference candidates.
"""
from fractions import Fraction
from itertools import product

from z3 import And, If, Ints, Not, Or, Solver, get_version_string, unsat

from curation.minhash_lsh import MinHashLSH


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def verify(name, assumptions, bad):
    solver = Solver()
    solver.add(*assumptions, bad)
    result = solver.check()
    require(result == unsat, f"{name}: {result}")
    print(f"UNSAT: {name}")


def proof_obligations():
    a, b, ref = Ints("a b ref")
    agree = lambda u, v: If(u == v, 1, 0)
    old, new, edit = agree(a, ref), agree(b, ref), If(a == b, 0, 1)
    verify("single-coordinate editing bound (both directions)", [],
           Or(old > new + edit, new > old + edit))

    o, n, e, do, dn, de = Ints("o n e do dn de")
    stable = lambda x, y, d: And(x <= y + d, y <= x + d)
    verify("empty vector (count invariant only)", [], Not(stable(0, 0, 0)))
    verify("one induction step on exact match counts",
           [stable(o, n, e), stable(do, dn, de)],
           Not(stable(o + do, n + dn, e + de)))

    oa, na, ob, nb = Ints("oa na ob nb")
    verify("strict margin greater than 2e preserves order",
           [e >= 0, oa <= na + e, nb <= ob + e, oa > ob + 2*e], na <= nb)
    # Tightness: a 2-coordinate query 00 vs 01, refs 00 and 11.
    x = (0, 0)
    y = (0, 1)
    same = tuple(x)
    other = (1, 1)
    actual = MinHashLSH.jaccard_similarity
    scores = tuple(actual(list(q), list(r)) for q in (x, y) for r in (same, other))
    require(scores == (1.0, 0.0, 0.5, 0.5), "concrete tie at exact 2e margin")
    print("Concrete boundary: n=2, e=1, lead=2 matches becomes a tie")


def concrete():
    count = rank = margins = edited_margins = pairs = 0
    domains = [(2, n) for n in (1, 2, 3, 4)] + [(3, 3)]
    for alphabet, n in domains:
        vectors = list(product(range(alphabet), repeat=n))
        # Check actual score against exact rational independently; retain
        # precomputed actual floats for subsequent strictly ordered comparisons.
        actual, matches = {}, {}
        for q, ref in product(vectors, repeat=2):
            m = sum(x == r for x, r in zip(q, ref))
            sc = MinHashLSH.jaccard_similarity(list(q), list(ref))
            require(sc == float(Fraction(m, n)), "Python scorer vs rational")
            actual[q, ref], matches[q, ref] = sc, m
            pairs += 1
        for q, edited in product(vectors, repeat=2):
            e = sum(x != y for x, y in zip(q, edited))
            for ref in vectors:
                require(abs(matches[q, ref] - matches[edited, ref]) <= e,
                        "count stability")
                count += 1
            for first, second in product(vectors, repeat=2):
                rank += 1
                if matches[q, first] > matches[q, second] + 2*e:
                    margins += 1
                    edited_margins += int(e > 0)
                    require(actual[edited, first] > actual[edited, second],
                            "strict leader changed despite >2e lead")
    require(edited_margins > 0, "no strict-margin cases with actual edits")
    print(f"scorer/rational pairs={pairs}, edit/reference triples={count}, "
          f"query/edit/reference-pair tuples={rank}, qualifying margins={margins}, "
          f"qualifying with a changed query={edited_margins}")


if __name__ == "__main__":
    print(f"z3={get_version_string()}")
    proof_obligations()
    concrete()
    print("PASS")
