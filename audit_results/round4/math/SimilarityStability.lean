import Lean

/-! Lean 4.22.0 proof. Finite coordinate lists; exact natural counts.
The reference vectors are fixed. No assumptions about the LSH candidate set. -/
namespace SimilarityStability

def agree (a b : Nat) : Nat := if a = b then 1 else 0
def editCost (a b : Nat) : Nat := if a = b then 0 else 1

structure Coord where
  oldQuery : Nat
  newQuery : Nat
  reference : Nat

def foldCount (f : Coord → Nat) : List Coord → Nat
  | [] => 0
  | c :: cs => f c + foldCount f cs

def before (c : Coord) := agree c.oldQuery c.reference
def afterEdit (c : Coord) := agree c.newQuery c.reference
def cost (c : Coord) := editCost c.oldQuery c.newQuery

theorem point_stability (a b r : Nat) :
    agree a r ≤ agree b r + editCost a b ∧
    agree b r ≤ agree a r + editCost a b := by
  by_cases hab : a = b <;> by_cases har : a = r <;> by_cases hbr : b = r <;>
    simp_all [agree, editCost]

theorem count_stability (cs : List Coord) :
    foldCount before cs ≤ foldCount afterEdit cs + foldCount cost cs ∧
    foldCount afterEdit cs ≤ foldCount before cs + foldCount cost cs := by
  induction cs with
  | nil => simp [foldCount]
  | cons c cs ih =>
    have hp : before c ≤ afterEdit c + cost c ∧
        afterEdit c ≤ before c + cost c :=
      point_stability c.oldQuery c.newQuery c.reference
    rcases ih with ⟨ih₁, ih₂⟩
    rcases hp with ⟨hp₁, hp₂⟩
    simp only [foldCount]
    constructor <;> omega

/-- Both comparisons use the same query edit. A strict lead remains strict
if its initial margin is more than twice the number of edited coordinates. -/
theorem rank_gap (oldA newA oldB newB edits : Nat)
    (lossA : oldA ≤ newA + edits) (gainB : newB ≤ oldB + edits)
    (margin : oldB + edits + edits < oldA) : newB < newA := by
  omega

/-- The reference pair is aligned to one old/new query coordinate by construction. -/
structure Comparison where
  oldQuery : Nat
  newQuery : Nat
  refA : Nat
  refB : Nat

def projectA (c : Comparison) : Coord := ⟨c.oldQuery, c.newQuery, c.refA⟩
def projectB (c : Comparison) : Coord := ⟨c.oldQuery, c.newQuery, c.refB⟩

/-- Changing the reference does not change the edit count of the query. -/
theorem same_edit_budget (cs : List Comparison) :
    foldCount cost (cs.map projectA) = foldCount cost (cs.map projectB) := by
  induction cs with
  | nil => rfl
  | cons c cs ih => simp only [List.map_cons, foldCount, ih]; rfl

/-- End-to-end *count* theorem: a single list supplies both fixed references
and both queries. The margin is the only premise; the individual score
bounds are derived from coordinates rather than assumed. -/
theorem rank_after_shared_edits (cs : List Comparison)
    (margin : foldCount before (cs.map projectB) +
      foldCount cost (cs.map projectA) + foldCount cost (cs.map projectA) <
      foldCount before (cs.map projectA)) :
    foldCount afterEdit (cs.map projectB) < foldCount afterEdit (cs.map projectA) := by
  have lossA := (count_stability (cs.map projectA)).1
  have gainB := (count_stability (cs.map projectB)).2
  rw [← same_edit_budget cs] at gainB
  exact rank_gap _ _ _ _ _ lossA gainB margin

/-- A lead of exactly twice the edit count can become a tie. -/
theorem equality_boundary :
    let cs : List Comparison := [⟨0, 0, 0, 1⟩, ⟨0, 1, 0, 1⟩]
    let a := cs.map projectA
    let b := cs.map projectB
    foldCount cost a = 1 ∧
      foldCount before a = foldCount before b + 2 * foldCount cost a ∧
      foldCount afterEdit a = foldCount afterEdit b := by decide

#print axioms equality_boundary
#print axioms point_stability
#print axioms count_stability
#print axioms rank_gap
#print axioms same_edit_budget
#print axioms rank_after_shared_edits

end SimilarityStability
