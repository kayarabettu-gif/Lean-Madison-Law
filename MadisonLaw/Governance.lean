/-!
# Vote thresholds of the Madison Common Council

Sources: Wis. Stat. §§ 62.09(8)(c),
62.11(3)(b), 66.0101(2)(a) and 17.12(1)(d); MGO §§ 2.01(2), 2.12, 2.18, 2.19, 2.34
and 2.37(6)(c)–(d) in the frozen Revision 27 edition, re-checked in Revision 28
Supplement 3. The numbers below are those extracted into `data/deepdives.json`;
`tools/test_deepdives.py` checks that they agree.

MGO 2.18(2) says an absence, abstention, vacancy or other failure to vote does not
change the number of votes needed, so every "of all members" threshold is computed
on the full council. The Mayor is not counted (MGO 2.01(2), 2.37(6)(d)).

These predicates test arithmetic only. They do not decide whether a meeting was
properly called, whether a member may vote, or which rule a court would apply.
-/

namespace MadisonLaw.Governance

/-- Seats on the Common Council: one alder per district. MGO 2.01(2) states that
"as currently constituted, quorum is fourteen (14) alderpersons", two thirds of
the members; `quorum_is_fourteen` shows that 20 seats give exactly that figure. -/
def seats : Nat := 20

/-- Quorum stated in MGO 2.01(2). -/
def quorumStated : Nat := 14

/-- `a/b` of `n`, rounded up as a vote count must be: `b * yes ≥ a * n`. -/
def atLeast (a b yes n : Nat) : Prop := a * n ≤ b * yes

instance (a b yes n : Nat) : Decidable (atLeast a b yes n) := by
  unfold atLeast; infer_instance

/-- MGO 2.18(1): a majority of all members (strictly more than half). -/
def majorityAll (yes : Nat) : Prop := seats < 2 * yes
/-- Wis. Stat. § 62.09(8)(c) veto override; § 66.0101(2)(a) charter ordinance;
MGO 2.34 suspension of the rules: two thirds of all members. -/
def twoThirdsAll (yes : Nat) : Prop := atLeast 2 3 yes seats
/-- MGO 2.19 appropriations; MGO 2.37(6)(d) and Wis. Stat. § 17.12(1)(d) removal:
three fourths of all members. -/
def threeFourthsAll (yes : Nat) : Prop := atLeast 3 4 yes seats
/-- MGO 2.37(6)(c): "an affirmative vote of all members of the Council". -/
def allMembers (yes : Nat) : Prop := yes = seats
/-- MGO 2.12 and 2.13: two thirds of the members present. -/
def twoThirdsPresent (yes present : Nat) : Prop := atLeast 2 3 yes present
/-- Wis. Stat. § 62.11(3)(b), MGO 2.01(2): two thirds of the members are a quorum. -/
def quorum (present : Nat) : Prop := atLeast 2 3 present seats

theorem quorum_is_fourteen (p : Nat) : quorum p ↔ quorumStated ≤ p := by
  unfold quorum atLeast seats quorumStated; omega

theorem majority_threshold (y : Nat) : majorityAll y ↔ 11 ≤ y := by
  unfold majorityAll seats; omega

theorem two_thirds_threshold (y : Nat) : twoThirdsAll y ↔ 14 ≤ y := by
  unfold twoThirdsAll atLeast seats; omega

theorem three_fourths_threshold (y : Nat) : threeFourthsAll y ↔ 15 ≤ y := by
  unfold threeFourthsAll atLeast seats; omega

/-- At a bare quorum, overriding a veto needs every alder in the room. -/
theorem bare_quorum_override_needs_everyone (yes : Nat) (h : yes ≤ quorumStated) :
    twoThirdsAll yes ↔ yes = quorumStated := by
  unfold twoThirdsAll atLeast seats quorumStated at *; omega

/-- At a bare quorum no appropriation can pass under MGO 2.19, even unanimously. -/
theorem bare_quorum_cannot_appropriate (yes : Nat) (h : yes ≤ quorumStated) :
    ¬ threeFourthsAll yes := by
  unfold threeFourthsAll atLeast seats quorumStated at *; omega

/-- With 14 present, 10 votes extend speaking time (two thirds of those present)
but the same 10 votes cannot suspend the rules (two thirds of all members). -/
theorem present_versus_all :
    twoThirdsPresent 10 14 ∧ ¬ twoThirdsAll 10 := by
  unfold twoThirdsPresent twoThirdsAll atLeast seats; omega

/-! ## MGO 2.37(6): one removal motion, two thresholds

Paragraph (c) requires "an affirmative vote of all members of the Council" and lets
the alder-respondent vote. Paragraph (d) requires "three-quarters (¾) of the
members", the threshold in Wis. Stat. § 17.12(1)(d). -/

/-- Unanimity implies three quarters, so applying both paragraphs is the same as (c). -/
theorem all_implies_three_fourths (y : Nat) (h : allMembers y) : threeFourthsAll y := by
  unfold allMembers threeFourthsAll atLeast seats at *; omega

/-- A 15–5 vote meets (d) and the statute, and fails (c). -/
theorem fifteen_five_splits :
    threeFourthsAll 15 ∧ ¬ allMembers 15 := by
  unfold threeFourthsAll allMembers atLeast seats; omega

/-- Every vote count from 15 to 19 is decided differently by the two paragraphs. -/
theorem disagreement_window (y : Nat) :
    (threeFourthsAll y ∧ ¬ allMembers y) ↔ (15 ≤ y ∧ y ≤ 19 ∨ 20 < y) := by
  unfold threeFourthsAll allMembers atLeast seats; omega

/-- Under (c), a respondent who votes no blocks removal: at most 19 others can vote yes. -/
theorem respondent_can_block (othersYes : Nat) (h : othersYes ≤ seats - 1) :
    ¬ allMembers othersYes := by
  unfold allMembers seats at *; omega

/-- Under (c), a single vacancy makes removal impossible, because 2.18(2) keeps the
count at 20 while at most 19 alders can vote. Under (d), 15 of 19 still suffice. -/
theorem vacancy_blocks_c_not_d (seated yes : Nat) (hs : seated = seats - 1) (hy : yes ≤ seated) :
    ¬ allMembers yes ∧ (15 ≤ yes → threeFourthsAll yes) := by
  unfold allMembers threeFourthsAll atLeast seats at *; omega

end MadisonLaw.Governance
