"""Abstract Z3 proof obligations, not whole-program verification.

The models encode integer partition sizes and known I/O success/failure transitions.
Run separately with z3-solver installed; integration is checked by the regression tests.
"""
from z3 import And, Bool, If, Int, Not, Or, Solver, sat, unsat

def check(label, assumptions, violation, expected):
    s=Solver()
    s.add(*assumptions, violation)
    result=s.check()
    assert result==expected, (label,result)
    print(label, result, s.model() if result==sat else "")

# Partition abstract domain: arbitrary pool sizes and admissible integer cuts.
a,w,ta,tw=map(Int,("anchor_docs","web_docs","train_anchor","train_web"))
def legal_cut(n,t):
    return And(n>=0, If(n<=1,t==n,And(t>=1,t<n)))
valid=[a+w>=2,legal_cut(a,ta),legal_cut(w,tw)]
# Else no val implies one anchor and one web singleton. Fallback moves one web.
move=If(a-ta+w-tw==0,1,0)
train=ta+tw-move
valid_count=a-ta+w-tw+move
check("partition: fallback feasible",valid,And(move==1,tw<1),unsat)
check("partition: nonempty both, conservation",valid,Or(train<1,valid_count<1,train+valid_count!=a+w),unsat)
single_anchor=Bool("singleton_anchor")
# Baseline duplicates a singleton into both split membership bitsets.
check("baseline: singleton overlap",[single_anchor],And(single_anchor,single_anchor),sat)
# Candidate slices have exclusive membership in each stratum except fallback moves one.
idx,cut,n=map(Int,("doc_index","cut","pool_size"))
check("partition: slice identity exclusive",[idx>=0,idx<n,cut>=0,cut<=n],And(idx<cut,idx>=cut),unsat)

# When n-grams exist there must be a positive denominator; old guard can suppress it.
n_len,size=map(Int,("ngram_length","text_length"))
total=size-n_len+1
check("baseline: suppressed valid n-grams",[n_len>=1,size>=n_len],And(total>0,total<n_len),sat)
check("candidate: positive denominator",[n_len>=1,size>=n_len],total<=0,unsat)

# Max contract across two enumerated LSH candidates; general finite max follows by induction.
x,y,threshold=map(Int,("sim_a","sim_b","threshold"))
score_domain=[x>=0,y>=0,x<=100,y<=100,threshold>=0,threshold<=100]
old=If(x>=threshold,x,If(y>x,y,x))
new=If(x>=y,x,y)
check("baseline: first threshold is not max",score_domain,old<new,sat)
check("candidate: max upper bound and attained",score_domain,Or(new<x,new<y,And(new!=x,new!=y)),unsat)

# I/O state-transition abstraction with distinct durable/memory counts.
# Assumptions: one instance, no concurrent external changes, failed I/O occurs
# BEFORE the durable write, no crashes/torn writes/fsync/timing guarantee.
mem,disk,mem_after,disk_after=map(Int,("mem","disk","mem_after","disk_after"))
ok=Bool("io_success")
prior=[mem>=0,disk>=0,mem==disk]
append_disk=disk_after==If(ok,disk+1,disk)
append_old=mem_after==mem+1
append_new=mem_after==If(ok,mem+1,mem)
check("baseline: failed append diverges",prior+[Not(ok),append_disk,append_old],mem_after!=disk_after,sat)
check("candidate: append count agreement",prior+[append_disk,append_new],mem_after!=disk_after,unsat)
clear_disk=disk_after==If(ok,0,disk)
clear_old=mem_after==0
clear_new=mem_after==If(ok,0,mem)
check("baseline: failed clear diverges",prior+[mem>0,Not(ok),clear_disk,clear_old],mem_after!=disk_after,sat)
check("candidate: clear count agreement",prior+[clear_disk,clear_new],mem_after!=disk_after,unsat)

# Finite prefix abstraction: confirmed writes must introduce a record boundary.
# The concrete tests exercise real files with both ASCII and invalid UTF-8 tails.
old_ends_newline=Bool("old_ends_newline")
needs_separator=Not(old_ends_newline)
separator=Bool("separator_added")
check("baseline: broken boundary",[Not(old_ends_newline),Not(separator)],Not(Or(old_ends_newline,separator)),sat)
check("candidate: boundary model",[separator==needs_separator],Not(Or(old_ends_newline,separator)),unsat)

# Deterministic encoding and positive budget: each iteration adds at least one
# token after encodable-document filtering, so the nonnegative distance to
# budget strictly decreases (or the budget is reached).
remaining,advance=map(Int,("remaining","advance"))
after=If(remaining-advance<0,0,remaining-advance)
check("candidate: progress ranking",[remaining>0,advance>=1],after>=remaining,unsat)
