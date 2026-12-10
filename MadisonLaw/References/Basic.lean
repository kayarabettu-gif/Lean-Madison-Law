import MadisonLaw.Inventory.Basic

/-! # Internal cross-references against the frozen heading set

A citation target is a section key (see `MadisonLaw.Inventory`). Resolution:

* **resolved**: the key, or its parent heading (`34.507.5 ↦ 34.507`), is a printed
  heading that is neither repealed nor reserved;
* **stale**: that heading exists but is marked repealed or reserved, or the key
  falls inside a printed range marked "Reserved for Future Use";
* **dangling**: none of the above. No heading of that number is printed at all.

Stale is not dangling. A stale target still has a printed heading; its rule is gone.
-/

namespace MadisonLaw.References

open MadisonLaw.Inventory

structure Index where
  heads : List Nat
  inactive : List Nat
  /-- Every number covered by a printed reserved/repealed range, other than its first. -/
  ranges : List Nat

def Index.ofChapters (cs : List Chapter) : Index :=
  ⟨cs.flatMap (·.heads), cs.flatMap (fun c => c.repealed ++ c.reserved),
   cs.flatMap (fun c => c.ranges.flatMap (·.2))⟩

/-- Drop a third component: `34.507.5 ↦ 34.507`, `28.100.1 ↦ 28.100`. -/
def parentKey (k : Nat) : Nat := k - k % 100

def inRange (rs : List Nat) (k : Nat) : Bool := rs.contains k

/-- 0 resolved, 1 stale, 2 dangling. -/
def Index.resolve (ix : Index) (k : Nat) : Nat :=
  if ix.heads.contains k then (if ix.inactive.contains k then 1 else 0)
  else if ix.heads.contains (parentKey k) then (if ix.inactive.contains (parentKey k) then 1 else 0)
  else if inRange ix.ranges k then 1 else 2

def Index.covers (ix : Index) (k : Nat) : Bool :=
  ix.heads.contains k || ix.heads.contains (parentKey k) || inRange ix.ranges k

/-- A target is dangling exactly when it is not covered by a heading, a parent heading
or a printed range. -/
theorem resolve_eq_two_iff (ix : Index) (k : Nat) :
    ix.resolve k = 2 ↔ ix.covers k = false := by
  unfold Index.resolve Index.covers
  by_cases h1 : ix.heads.contains k <;> by_cases h2 : ix.heads.contains (parentKey k) <;>
    by_cases h3 : inRange ix.ranges k <;> simp_all <;> split <;> simp_all

structure Audit where
  targets : Nat
  citations : Nat
  dangling : List (Nat × Nat)
  stale : List (Nat × Nat)
  deriving DecidableEq, Repr

/-- `ts` lists (target key, occurrences). Dangling and stale keep the occurrence counts. -/
def audit (ix : Index) (ts : List (Nat × Nat)) : Audit :=
  ⟨ts.length, ts.foldl (fun n t => n + t.2) 0,
   ts.filter (fun t => ix.resolve t.1 == 2), ts.filter (fun t => ix.resolve t.1 == 1)⟩

structure Total where
  targets : Nat
  citations : Nat
  danglingCitations : Nat
  danglingTargets : Nat
  staleCitations : Nat
  staleTargets : Nat
  deriving DecidableEq, Repr

def occurrences (xs : List (Nat × Nat)) : Nat := xs.foldl (fun n t => n + t.2) 0

def total (a : Audit) : Total :=
  ⟨a.targets, a.citations, occurrences a.dangling, a.dangling.length,
   occurrences a.stale, a.stale.length⟩

def aggregate (xs : List Audit) : Total :=
  xs.foldl (fun acc a => let t := total a
    ⟨acc.targets + t.targets, acc.citations + t.citations,
     acc.danglingCitations + t.danglingCitations, acc.danglingTargets + t.danglingTargets,
     acc.staleCitations + t.staleCitations, acc.staleTargets + t.staleTargets⟩)
    ⟨0, 0, 0, 0, 0, 0⟩

end MadisonLaw.References
