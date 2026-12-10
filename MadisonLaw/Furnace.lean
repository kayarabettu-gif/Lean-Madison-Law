/-!
# MGO 30.13: one threshold in figures, another in words

MGO 30.13, frozen Revision 27 p. 2021 (unchanged in Rev. 28 Supp. 3, checked online
2026-12-09), sizes furnaces for one- and two-family structures in two paragraphs:

* (1) "with a BTU requirement NOT in excess of one hundred twenty thousand (120,000) BTU
  per hour";
* (2) "having a BTU requirement in excess of one hundred twenty (120,000) BTU per hour".

In paragraph (2) the words say 120 and the figures say 120,000. Read by the figures, the
two paragraphs split every load exactly once. Read by the words, both paragraphs claim
every load from 121 to 120,000 BTU per hour. Which reading governs is not decided here.
-/

namespace MadisonLaw.Furnace

def para1 (btu : Nat) : Prop := btu ≤ 120000
def para2Figures (btu : Nat) : Prop := 120000 < btu
def para2Words (btu : Nat) : Prop := 120 < btu

/-- By the figures, exactly one paragraph applies to every load. -/
theorem figures_partition (btu : Nat) : (para1 btu ∨ para2Figures btu) ∧ ¬ (para1 btu ∧ para2Figures btu) := by
  unfold para1 para2Figures; omega

/-- By the words, both paragraphs apply exactly to the loads from 121 to 120,000. -/
theorem words_overlap (btu : Nat) : (para1 btu ∧ para2Words btu) ↔ (121 ≤ btu ∧ btu ≤ 120000) := by
  unfold para1 para2Words; omega

/-- A typical house furnace of 80,000 BTU per hour falls under both paragraphs on the
words reading. -/
theorem typical_house : para1 80000 ∧ para2Words 80000 := by
  unfold para1 para2Words; omega

end MadisonLaw.Furnace
