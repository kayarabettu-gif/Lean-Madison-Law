/-! # Drafting consistency: numbers stated twice, and forfeiture ranges

Madison writes most numbers twice, in words and in figures: "thirty (30) days",
"fifty dollars ($50)". `tools/consistency.py` reads every such pair from the frozen
text and records both values; it also records every forfeiture range "not less than
$X nor more than $Y" and, where the text numbers the offences (first, second, third),
groups a section's graduated schedule into a chain.

Lean then computes, over the whole list:
* the pairs whose words and figures disagree,
* the ranges whose minimum exceeds their maximum, and
* the steps in a graduated schedule where a later offence has a lower minimum or a
  lower maximum than the one before it.

Section numbers are keys as in `MadisonLaw.Inventory`. Amounts are in cents. -/

namespace MadisonLaw.Drafting

/-- (section key, value of the words, value of the figures). -/
abbrev Pair := Nat × Nat × Nat

def mismatches (ps : List Pair) : List Pair := ps.filter (fun p => p.2.1 != p.2.2)

structure Range where
  sec : Nat
  chain : Nat
  ordinal : Nat
  lo : Nat
  hi : Nat
  deriving DecidableEq, Repr

def inverted (rs : List Range) : List Range := rs.filter (fun r => decide (r.hi < r.lo))

/-- Consecutive members of one graduated schedule (same nonzero chain) where the later
offence is cheaper at either end. -/
def decreasingSteps : List Range → List (Range × Range)
  | a :: b :: rest =>
    (if a.chain != 0 && a.chain == b.chain && (decide (b.lo < a.lo) || decide (b.hi < a.hi))
      then [(a, b)] else []) ++ decreasingSteps (b :: rest)
  | _ => []

/-! ## Subsections -/

/-- `printed` lists, for each cited section, the first-level subsection labels it prints
("(2a)" is 201, "(10)" is 1000); `cited` lists (section, label, occurrences). A citation
counts as missing when its section prints labels and none of them is the cited one. -/
def missingSubsections (printed : List (Nat × List Nat)) (cited : List (Nat × Nat × Nat)) :
    List (Nat × Nat × Nat) :=
  cited.filter (fun c => match printed.lookup c.1 with
    | some ls => !ls.isEmpty && !ls.contains c.2.1
    | none => false)

end MadisonLaw.Drafting
