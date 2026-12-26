import Std

namespace Scanvik.R8

/-- Abstract a finite, already comparable score by its integer rank. The first
coordinate distinguishes rows; only the second coordinate is a sort key. -/
abbrev Row := Nat × Nat

/-- Right-fold insertion: the new row was encountered earlier in the source,
so an equal score goes BEFORE existing equal scores. -/
def ins (x : Row) : List Row → List Row
  | [] => [x]
  | y :: ys => if x.2 ≥ y.2 then x :: y :: ys else y :: ins x ys

private theorem take_before_succ (xs : List Row) (n : Nat) :
    (xs.take (n+1)).take n = xs.take n := by
  induction n generalizing xs with
  | zero => simp
  | succ n ih =>
    cases xs with
    | nil => simp
    | cons x xs => simp [ih]

theorem take_ins_take (x : Row) (k : Nat) (xs : List Row) :
    (ins x (xs.take k)).take k = (ins x xs).take k := by
  induction k generalizing xs with
  | zero => simp
  | succ k ih =>
    cases xs with
    | nil => simp
    | cons y ys =>
      by_cases h : x.2 ≥ y.2
      · simp only [List.take_succ_cons, ins, if_pos h, List.cons.injEq,
          true_and]
        cases k with
        | zero => rfl
        | succ n => exact by simpa using take_before_succ ys n
      · simp [ins, h, ih]

def full (xs : List Row) : List Row := xs.foldr ins []

def bounded (k : Nat) (xs : List Row) : List Row :=
  xs.foldr (fun x acc => (ins x acc).take k) []

/-- Removing rows outside the current top-k at EVERY step, not merely at the
end, yields the same ordered prefix (identities included), for all k and lists. -/
theorem bounded_eq_prefix (k : Nat) (xs : List Row) :
    bounded k xs = (full xs).take k := by
  induction xs with
  | nil => simp [bounded, full]
  | cons x xs ih =>
    change (ins x (bounded k xs)).take k = (ins x (full xs)).take k
    rw [ih, take_ins_take]

theorem full_constant (score : Nat) (ids : List Nat) :
    full (ids.map (fun id => (id, score))) = ids.map (fun id => (id, score)) := by
  induction ids with
  | nil => rfl
  | cons id ids ih =>
    change ins (id, score) (full (ids.map _)) = (id, score) :: ids.map _
    rw [ih]
    cases ids <;> simp [ins]

theorem ties_keep_earliest (score k : Nat) (ids : List Nat) :
    bounded k (ids.map (fun id => (id, score))) =
       (ids.map (fun id => (id, score))).take k := by
  rw [bounded_eq_prefix, full_constant]

#print axioms take_ins_take
#print axioms bounded_eq_prefix
#print axioms full_constant
#print axioms ties_keep_earliest

end Scanvik.R8
