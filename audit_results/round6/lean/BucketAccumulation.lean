import Lean

/-! Exact integer abstraction of ordered signed bucket updates.
This is not a floating-point or buffer representation model. -/
namespace BucketAccumulation

abbrev Bucket := Nat
abbrev Counts := Bucket → Int

structure Contribution where
  bucket : Bucket
  delta : Int

def applyUpdate (counts : Counts) (entry : Contribution) : Counts :=
  fun i => if i = entry.bucket then counts i + entry.delta else counts i

def encode (start : Counts) (entries : List Contribution) : Counts :=
  entries.foldl applyUpdate start

/-- Independent expression that filters only the contributions to a given bucket. -/
def bucketSum (i : Bucket) (entries : List Contribution) : Int :=
  ((entries.filter (fun entry => entry.bucket == i)).map Contribution.delta).sum

/-- For every initial vector, finite ordered input list and queried coordinate,
the accumulated value equals the starting value plus its matching contributions.
Other bucket updates, including colliding updates to one another, do not enter
the expression for this coordinate.  Arbitrary signed integer deltas are allowed. -/
theorem coordinate_sum (start : Counts) (entries : List Contribution) (i : Bucket) :
    encode start entries i = start i + bucketSum i entries := by
  induction entries generalizing start with
  | nil => simp [encode, bucketSum]
  | cons e es ih =>
    rw [show encode start (e :: es) = encode (applyUpdate start e) es from rfl]
    rw [ih]
    by_cases hit : e.bucket = i
    · subst i
      simp [applyUpdate, bucketSum, Int.add_assoc]
    · have miss : i ≠ e.bucket := fun h => hit h.symm
      simp [applyUpdate, bucketSum, hit, miss]

/-- No matching contributions means the initial coordinate is unchanged. -/
theorem untouched_coordinate (start : Counts) (entries : List Contribution) (i : Bucket)
    (h : ∀ e ∈ entries, e.bucket ≠ i) :
    encode start entries i = start i := by
  rw [coordinate_sum]
  have noHits : entries.filter (fun e => e.bucket == i) = [] := by
    apply List.filter_eq_nil_iff.mpr
    intro e he
    simp [h e he]
  simp [bucketSum, noHits]

/-- Independent coordinates: when the matching contribution totals agree,
the two finite update sequences give the same final coordinate. -/
theorem equal_totals_equal_coordinate
    (start₁ start₂ : Counts) (xs ys : List Contribution) (i : Bucket)
    (hStart : start₁ i = start₂ i) (hTotal : bucketSum i xs = bucketSum i ys) :
    encode start₁ xs i = encode start₂ ys i := by
  rw [coordinate_sum, coordinate_sum, hStart, hTotal]

#print axioms coordinate_sum
#print axioms untouched_coordinate
#print axioms equal_totals_equal_coordinate

end BucketAccumulation
