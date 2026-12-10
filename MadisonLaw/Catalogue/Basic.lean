/-! # Legistar ordinance catalogue: exact checks over a frozen projection

Matter IDs are Legistar's integer `MatterId`. Relation links are grouped by target
and split into 64 disjoint buckets by `id % 64`, as in the Montréal catalogue.
Enactment numbers `ORD-YY-NNNNN` are encoded as `YY·100000 + NNNNN`.

Lean checks the arithmetic and set membership over these lists. Reading the API,
choosing the fields and building the lists is done by `tools/fetch_legistar.py`
and `tools/catalogue.py`. -/

namespace MadisonLaw.Catalogue

abbrev Links := List (Nat × List Nat)

def strictlyAfter (prev : Nat) : List Nat → Bool
  | [] => true
  | x :: rest => decide (prev < x) && strictlyAfter x rest

def increasing : List Nat → Bool
  | [] => true
  | x :: rest => strictlyAfter x rest

structure Audit where
  validPartition : Bool
  rows : Nat
  links : Nat
  absent : List (Nat × Nat)
  selfLinks : List Nat
  maxIncoming : Nat
  deriving DecidableEq, Repr

/-- `absent` pairs a relation target that is not an ordinance matter in the snapshot
with the number of links to it. Such a target is usually a resolution or another
kind of Legistar file, so "absent" means "outside this catalogue", not "missing". -/
def audit (bucket : Nat) (ids : List Nat) (groups : Links) : Audit :=
  let targets := groups.map Prod.fst
  { validPartition := increasing ids && increasing targets &&
        ids.all (fun id => id % 64 == bucket) &&
        groups.all (fun g => g.1 % 64 == bucket && !g.2.isEmpty && increasing g.2)
    rows := ids.length
    links := groups.foldl (fun n g => n + g.2.length) 0
    absent := (groups.filter (fun g => !(ids.contains g.1))).map (fun g => (g.1, g.2.length))
    selfLinks := (groups.filter (fun g => g.2.contains g.1)).map Prod.fst
    maxIncoming := groups.foldl (fun n g => max n g.2.length) 0 }

structure Total where
  valid : Bool
  rows : Nat
  links : Nat
  absentTargets : Nat
  absentLinks : Nat
  selfLinks : Nat
  maxIncoming : Nat
  deriving DecidableEq, Repr

def total (r : Audit) : Total :=
  ⟨r.validPartition, r.rows, r.links, r.absent.length,
    r.absent.foldl (fun n p => n + p.2) 0, r.selfLinks.length, r.maxIncoming⟩

def combine (a b : Total) : Total :=
  ⟨a.valid && b.valid, a.rows + b.rows, a.links + b.links,
   a.absentTargets + b.absentTargets, a.absentLinks + b.absentLinks,
   a.selfLinks + b.selfLinks, max a.maxIncoming b.maxIncoming⟩

def aggregate (xs : List Total) : Total :=
  xs.foldl combine ⟨true, 0, 0, 0, 0, 0, 0⟩

/-! ## Code → catalogue: enactment numbers cited in history notes -/

structure YearAudit where
  valid : Bool
  legistar : Nat
  cited : Nat
  occurrences : Nat
  absent : List (Nat × Nat)
  deriving DecidableEq, Repr

/-- `legistar` holds the year's Legistar enactment numbers; `cited` pairs each number
cited in a history note of the frozen code with its occurrences. -/
def auditYear (yy : Nat) (legistar : List Nat) (cited : List (Nat × Nat)) : YearAudit :=
  ⟨increasing legistar && increasing (cited.map Prod.fst) &&
     legistar.all (fun k => k / 100000 == yy) && cited.all (fun c => c.1 / 100000 == yy),
   legistar.length, cited.length, cited.foldl (fun n c => n + c.2) 0,
   cited.filter (fun c => !legistar.contains c.1)⟩

structure EnactTotal where
  valid : Bool
  legistar : Nat
  cited : Nat
  occurrences : Nat
  absentNumbers : Nat
  absentOccurrences : Nat
  deriving DecidableEq, Repr

def enactAggregate (xs : List YearAudit) : EnactTotal :=
  xs.foldl (fun t y => ⟨t.valid && y.valid, t.legistar + y.legistar, t.cited + y.cited,
    t.occurrences + y.occurrences, t.absentNumbers + y.absent.length,
    t.absentOccurrences + y.absent.foldl (fun n c => n + c.2) 0⟩) ⟨true, 0, 0, 0, 0, 0⟩

end MadisonLaw.Catalogue
