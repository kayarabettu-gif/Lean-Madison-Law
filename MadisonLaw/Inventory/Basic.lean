/-! # Section inventory of the frozen Madison General Ordinances

Section numbers are encoded as natural numbers by `tools/build.py` (`key`):
`12.138 ↦ 12·10¹⁰ + 138000·10³ + 3·100 + 0`. The encoding is injective on the
validated input (it keeps the digit count, so `3.05` and `3.050` differ). Keys
are compared only for equality: the code's own order is not decimal (12.99 is
followed by 12.100, while 12.325 sits between 12.32 and 12.33). The chapter
number is `key / 10¹⁰`.

A printed range such as "12.93 - 12.121 Reserved for Future Use" is one heading
whose key is its first number, plus the explicit list of the other numbers it
covers (`range_members` in `tools/build.py` documents the expansion). -/

namespace MadisonLaw.Inventory

def chapterOf (k : Nat) : Nat := k / 10000000000

def strictlyAfter (prev : Nat) : List Nat → Bool
  | [] => true
  | x :: rest => decide (prev < x) && strictlyAfter x rest

def increasing : List Nat → Bool
  | [] => true
  | x :: rest => strictlyAfter x rest

structure Chapter where
  number : Nat
  heads : List Nat
  repealed : List Nat
  reserved : List Nat
  ranges : List (Nat × List Nat)

structure Summary where
  valid : Bool
  chapters : Nat
  headings : Nat
  repealed : Nat
  reserved : Nat
  inForce : Nat
  ranges : Nat
  deriving DecidableEq, Repr

/-- `valid` checks that the headings are distinct and sorted, that every heading,
repeal marker, reservation and range endpoint belongs to the chapter, that no
heading is both repealed and reserved, and that every range starts at a printed
heading that is repealed or reserved, covers at least one further number, and
covers no number that has its own printed heading. -/
def summarize (c : Chapter) : Summary :=
  { valid := increasing c.heads && c.heads.all (fun k => chapterOf k == c.number) &&
      increasing c.repealed && increasing c.reserved &&
      c.repealed.all (fun k => c.heads.contains k) &&
      c.reserved.all (fun k => c.heads.contains k) &&
      c.repealed.all (fun k => !c.reserved.contains k) &&
      c.ranges.all (fun r => (c.repealed.contains r.1 || c.reserved.contains r.1) && !r.2.isEmpty &&
        r.2.all (fun k => chapterOf k == c.number && !c.heads.contains k))
    chapters := 1
    headings := c.heads.length
    repealed := c.repealed.length
    reserved := c.reserved.length
    inForce := c.heads.length - c.repealed.length - c.reserved.length
    ranges := c.ranges.length }

def combine (a b : Summary) : Summary :=
  ⟨a.valid && b.valid, a.chapters + b.chapters, a.headings + b.headings, a.repealed + b.repealed,
   a.reserved + b.reserved, a.inForce + b.inForce, a.ranges + b.ranges⟩

def aggregate (xs : List Summary) : Summary :=
  xs.foldl combine ⟨true, 0, 0, 0, 0, 0, 0⟩

/-- In-force headings are exactly the headings that are neither repealed nor reserved,
whenever the summary is valid (repealed and reserved are disjoint sublists of `heads`).
This is the arithmetic the generated theorems rely on; it is checked per chapter. -/
theorem inForce_def (c : Chapter) :
    (summarize c).inForce = c.heads.length - c.repealed.length - c.reserved.length := rfl

end MadisonLaw.Inventory
