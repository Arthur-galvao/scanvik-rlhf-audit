import Std

/- Abstract natural use: input rows have already been normalized, and keys are
   fresh. An error token stands for the first ordinary per-row validation error.
   This is a model of visible final state, NOT of allocation or FP arithmetic. -/
namespace DenseBatch

variable {K R E : Type}
abbrev State (K R : Type) := List K × List R
abbrev Input (K R E : Type) := Except E (K × R)

def columns (xs : List (K × R)) : State K R :=
  (xs.map Prod.fst, xs.map Prod.snd)

def publish (s : State K R) (xs : List (K × R)) : State K R :=
  (s.1 ++ (columns xs).1, s.2 ++ (columns xs).2)

/-- Existing repeated single-row update. Validation failures preserve prefix. -/
def singles (s : State K R) : List (Input K R E) → State K R × Option E
  | [] => (s, none)
  | .error e :: _ => (s, some e)
  | .ok p :: rest => singles (s.1 ++ [p.1], s.2 ++ [p.2]) rest

/-- Buffer accepted rows and return the first error, ignoring later inputs. -/
def collect : List (Input K R E) → List (K × R) × Option E
  | [] => ([], none)
  | .error e :: _ => ([], some e)
  | .ok p :: rest =>
    let t := collect rest
    (p :: t.1, t.2)

def bulk (s : State K R) (events : List (Input K R E)) : State K R × Option E :=
  (publish s (collect events).1, (collect events).2)

/-- Every finite input and every initial column state agree at return/first error. -/
theorem bulk_eq_singles (s : State K R) (events : List (Input K R E)) :
    bulk s events = singles s events := by
  induction events generalizing s with
  | nil => simp [bulk, collect, singles, publish, columns]
  | cons e rest ih =>
    cases e with
    | error => simp [bulk, collect, singles, publish, columns]
    | ok p =>
      rw [singles, ← ih]
      simp [bulk, collect, publish, columns, List.append_assoc]

/-- For a valid finite prefix followed by an error, precisely that prefix is
    returned, with the same error, independently of the suffix. -/
theorem failure_prefix (s : State K R) (good : List (K × R)) (err : E)
    (tail : List (Input K R E)) :
    bulk s (good.map Except.ok ++ .error err :: tail) = (publish s good, some err) := by
  suffices h : collect (good.map Except.ok ++ .error err :: tail) = (good, some err) by
    simp [bulk, h]
  induction good with
  | nil => rfl
  | cons p ps ih => simp [collect, ih]

/-- A batch starting with aligned columns has exactly the old pairs followed by
    the accepted pairs, in order. Zip alone could hide a dropped trailing row;
    this statement is equality of both entire columns. -/
theorem columns_exact (prior : List (K × R)) (events : List (Input K R E)) :
    (bulk (columns prior) events).1 = columns (prior ++ (collect events).1) := by
  simp [bulk, publish, columns]

/-- Positional interpretation: the two columns zip back to exactly the pairs
    appended, including metadata-independent row values and exact order. -/
theorem zip_columns (xs : List (K × R)) :
    List.zip (columns xs).1 (columns xs).2 = xs := by
  induction xs with
  | nil => rfl
  | cons p ps ih =>
    cases p
    simp [columns, List.zip] at ih ⊢

theorem row_id_alignment (prior : List (K × R)) (events : List (Input K R E)) :
    let out := (singles (columns prior) events).1
    List.zip out.1 out.2 = prior ++ (collect events).1 := by
  dsimp only
  rw [← bulk_eq_singles, columns_exact, zip_columns]

example : bulk ([2], [8]) ([.ok (3, 7), .error 42, .ok (9, 0)] :
    List (Input Nat Nat Nat)) = (([2, 3], [8, 7]), some 42) := by decide
example : bulk ([], []) ([.ok (3, 7), .ok (9, 0)] : List (Input Nat Nat Nat)) =
    (([3, 9], [7, 0]), none) := by decide
example : bulk ([2], [8]) ([.error 42, .ok (9, 0)] : List (Input Nat Nat Nat)) =
    (([2], [8]), some 42) := by decide

#print axioms bulk_eq_singles
#print axioms failure_prefix
#print axioms columns_exact
#print axioms zip_columns
#print axioms row_id_alignment

end DenseBatch
