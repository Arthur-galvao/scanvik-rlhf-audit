import Std

namespace Scanvik.R8.Lex

abbrev Token := List Char
def key4 (t : Token) := t.take 4
/-- Sum of the two truncated directional subtractions = absolute difference. -/
def gap (a b : Nat) := (a-b)+(b-a)
def linear (t : Token) (ctx : List Token) : Prop :=
  ∃ c ∈ ctx, t = c ∨
    (4 ≤ t.length ∧ 4 ≤ c.length ∧ key4 t = key4 c ∧ gap t.length c.length ≤ 6)

def wanted (claim ctx : List Token) : List Token :=
  (claim.filter (fun t => decide (4 ≤ t.length ∧ t ∉ ctx))).map key4

/-- List of bucket entries, modelled extensionally. Duplicating entries does
not change membership; set vs list representation has no semantic weight here. -/
def entries (claim ctx : List Token) : List (Token × Nat) :=
  (ctx.filter (fun c => decide (4 ≤ c.length ∧ key4 c ∈ wanted claim ctx))).map
      (fun c => (key4 c, c.length))

def indexed (t : Token) (claim ctx : List Token) : Prop :=
  t ∈ ctx ∨ (4 ≤ t.length ∧ ∃ n, (key4 t, n) ∈ entries claim ctx ∧
    t.length - 6 ≤ n ∧ n ≤ t.length + 6)

theorem gap_iff_interval (a b : Nat) : gap a b ≤ 6 ↔ a-6 ≤ b ∧ b ≤ a+6 := by
  unfold gap
  omega

theorem index_correct (claim ctx : List Token) (t : Token) (ht : t ∈ claim) :
    linear t ctx ↔ indexed t claim ctx := by
  constructor
  · rintro ⟨c, hc, (he | ⟨htl, hcl, hp, hg⟩)⟩
    · exact Or.inl (he ▸ hc)
    · by_cases present : t ∈ ctx
      · exact Or.inl present
      · have want : key4 c ∈ wanted claim ctx := by
          unfold wanted
          apply List.mem_map.mpr
          exact ⟨t, List.mem_filter.mpr ⟨ht, by simp [htl, present]⟩, hp⟩
        refine Or.inr ⟨htl, c.length, ?_, (gap_iff_interval _ _).mp hg⟩
        unfold entries
        apply List.mem_map.mpr
        exact ⟨c, List.mem_filter.mpr ⟨hc, by simp [hcl, want]⟩, by simp [hp]⟩
  · rintro (he | ⟨htl, n, hn, hlo, hhi⟩)
    · exact ⟨t, he, Or.inl rfl⟩
    · obtain ⟨c, hc, eq⟩ := List.mem_map.mp hn
      have hc' := List.mem_filter.mp hc
      have prop : 4 ≤ c.length ∧ key4 c ∈ wanted claim ctx := of_decide_eq_true hc'.2
      obtain ⟨hp, hl⟩ := Prod.mk.inj eq
      exact ⟨c, hc'.1, Or.inr ⟨htl, prop.1, hp.symm,
        (gap_iff_interval _ _).mpr (hl ▸ ⟨hlo, hhi⟩)⟩⟩

/-- Counts occurrences, not unique tokens. Apply to either the original
content-token list or one representative per member of the unique-token set. -/
noncomputable def hits (p : Token → Prop) (xs : List Token) : Nat :=
  open Classical in (xs.filter (fun t => decide (p t))).length

theorem hit_count_correct (claim ctx xs : List Token) (sub : ∀ x ∈ xs, x ∈ claim) :
    hits (fun t => linear t ctx) xs = hits (fun t => indexed t claim ctx) xs := by
  classical
  unfold hits
  congr 1
  apply List.filter_congr
  intro t ht
  simp [(index_correct claim ctx t (sub t ht))]

#print axioms gap_iff_interval
#print axioms index_correct
#print axioms hit_count_correct
end Scanvik.R8.Lex
