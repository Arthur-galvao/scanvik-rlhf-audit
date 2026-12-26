import Lean

/-! Standalone Lean 4 draft. Finite coordinate lists; exact natural counts.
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

end SimilarityStability
