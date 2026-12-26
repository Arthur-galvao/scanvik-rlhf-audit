"""Z3 proofs over abstract real-valued fusion contracts; not floating-point code verification."""
from z3 import And, Or, Reals, Solver, unsat


def prove(name, assumptions, bad_case):
    solver=Solver()
    solver.add(assumptions,bad_case)
    assert solver.check()==unsat,name
    print(name+": UNSAT counterexample")


def main():
    alpha,bm25,dense,low,value,high,k,rank,w = Reals("alpha bm25 dense low value high k rank w")
    weighted = alpha*bm25+(1-alpha)*dense
    valid_domain = And(alpha>=0,alpha<=1,bm25>=0,bm25<=1,dense>=0,dense<=1)
    prove("Convex blend bounds", valid_domain, Or(weighted<0,weighted>1))
    prove("Pure lexical endpoint", And(valid_domain,alpha==1), weighted!=bm25)
    prove("Pure dense endpoint", And(valid_domain,alpha==0), weighted!=dense)
    normalized=(value-low)/(high-low)
    prove("Nonconstant min-max bounds",And(low<high,low<=value,value<=high),
          Or(normalized<0,normalized>1))
    # Because denominators k+rank and k+1 are positive, the cross-multiplied
    # inequality establishes w/(k+rank) <= w/(k+1).
    prove("RRF contribution denominator positive",And(k>=0,rank>=1),k+rank<=0)
    prove("RRF contribution upper bound",And(k>=0,rank>=1,w>=0),w*(k+1)>w*(k+rank))


if __name__=="__main__":
    main()
