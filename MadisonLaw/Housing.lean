/-!
# Rental heat: MGO 27.04(2)(h) and the City's heating page

MGO 27.04(2)(h), frozen Revision 27 p. 1513 (unchanged in Rev. 28 Supp. 3):
"A minimum temperature of sixty-seven degrees Fahrenheit (67°) shall be maintained in
all habitable rooms, kitchens and bathrooms. The occupant of a room or an apartment
may maintain a lesser temperature than is specified above as long as it does not
affect the temperature in other habitable areas of the building."

The City's "Heating and Cold Weather" page (retrieved 2026-12-08) says "67 F must be
maintained at all times" and cites MGO 27.04(2)(h).

Temperatures are whole degrees Fahrenheit. The model checks the arithmetic of each
rule. It does not decide what a building inspector would find. -/

namespace MadisonLaw.Housing

/-- MGO 27.04(2)(h); checked against `data/deepdives.json` by the tests. -/
def minimumF : Nat := 67

structure Room where
  tempF : Nat
  /-- The occupant chose a lower setting for this room or apartment. -/
  occupantChoseLower : Bool
  /-- The lower setting affects the temperature of other habitable areas. -/
  affectsOthers : Bool

/-- A room meets the ordinance if it is at least 67 °F, or the occupant chose a
lower temperature that does not affect other habitable areas. -/
def Room.ordinanceOk (r : Room) : Prop :=
  minimumF ≤ r.tempF ∨ (r.occupantChoseLower = true ∧ r.affectsOthers = false)

/-- The guidance page's sentence, read literally: at least 67 °F at all times. -/
def Room.guidanceOk (r : Room) : Prop := minimumF ≤ r.tempF

instance (r : Room) : Decidable r.ordinanceOk := by unfold Room.ordinanceOk; infer_instance
instance (r : Room) : Decidable r.guidanceOk := by unfold Room.guidanceOk; infer_instance

/-- Whatever meets the guidance meets the ordinance. -/
theorem guidance_stricter (r : Room) (h : r.guidanceOk) : r.ordinanceOk := Or.inl h

/-- A tenant who turns their own apartment down to 64 °F without affecting anyone
else complies with the ordinance but not with the guidance sentence. -/
theorem occupant_exception_omitted :
    let r : Room := ⟨64, true, false⟩
    r.ordinanceOk ∧ ¬ r.guidanceOk := by decide

/-- The minimum applies room by room. A unit whose rooms average 67.5 °F can still
fall short: a 70 °F living room does not offset a 65 °F bedroom. -/
def unitOk (rooms : List Room) : Prop := ∀ r ∈ rooms, r.ordinanceOk

theorem no_averaging :
    let living : Room := ⟨70, false, false⟩
    let bedroom : Room := ⟨65, false, false⟩
    2 * minimumF ≤ living.tempF + bedroom.tempF ∧ ¬ unitOk [living, bedroom] := by
  refine ⟨by decide, ?_⟩
  intro h
  have := h ⟨65, false, false⟩ (by simp)
  revert this; decide

end MadisonLaw.Housing
