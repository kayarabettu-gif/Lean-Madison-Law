/-!
# Sidewalk snow: MGO 10.28(1) and the City's sidewalk page

MGO 10.28(1), frozen Revision 27 p. 798 (unchanged in Rev. 28 Supp. 3): the owner
shall remove snow and ice "not later than 12:00 noon of the day after the snow or ice
has accumulated on the sidewalk, regardless of the source of accumulation". A first
offense carries a forfeiture of $20 to $50.

The City's "Sidewalks" page (retrieved 2026-12-08): "You need to shovel your sidewalks
by noon the day after the snow stops."

Time is counted in minutes from midnight of day 0. The model fixes two readings of
the trigger and compares them. It does not decide which reading a court would adopt.
-/

namespace MadisonLaw.Snow

def minutesPerDay : Nat := 1440

/-- MGO 10.28(1): noon. Checked against `data/deepdives.json` by the tests. -/
def deadlineHour : Nat := 12

/-- Noon of the day after the day containing minute `t`. -/
def noonDayAfter (t : Nat) : Nat := (t / minutesPerDay + 1) * minutesPerDay + deadlineHour * 60

/-- The guidance deadline runs from when the snow stops. -/
def guidanceDeadline (stops : Nat) : Nat := noonDayAfter stops

/-- One reading of the ordinance: the deadline runs from the first accumulation. -/
def ordinanceDeadlineFirst (accumulates : Nat) : Nat := noonDayAfter accumulates

/-- Under either rule the owner always gets more than 12 and at most 36 hours. -/
theorem notice_bounds (t : Nat) : t + 12 * 60 < noonDayAfter t ∧ noonDayAfter t ≤ t + 36 * 60 := by
  unfold noonDayAfter minutesPerDay deadlineHour; omega

/-- Snow that settles at 11:59 p.m. must be gone by noon: 12 hours and 1 minute. -/
theorem shortest_notice : noonDayAfter 1439 - 1439 = 721 := by decide

/-- A storm that starts accumulating at 10 p.m. on day 0 and stops at 3 a.m. on day 1:
on the first-accumulation reading the ordinance deadline is noon on day 1, while the
guidance gives until noon on day 2, a full day later. -/
theorem overnight_storm :
    ordinanceDeadlineFirst (22 * 60) = 2160 ∧ guidanceDeadline (1440 + 3 * 60) = 3600 ∧
    guidanceDeadline (1440 + 3 * 60) - ordinanceDeadlineFirst (22 * 60) = minutesPerDay := by decide

/-- When the snow starts and stops on the same day, the readings agree. -/
theorem same_day_agrees (a s : Nat) (h : a / minutesPerDay = s / minutesPerDay) :
    ordinanceDeadlineFirst a = guidanceDeadline s := by
  unfold ordinanceDeadlineFirst guidanceDeadline noonDayAfter; rw [h]

/-- MGO 10.28(1) first-offense forfeiture range, in dollars. -/
def firstOffense : Nat × Nat := (20, 50)

end MadisonLaw.Snow
