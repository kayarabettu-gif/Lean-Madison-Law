
# Madison law in Lean 4


To remove an alder, Madison's Common Council rules say, in consecutive paragraphs, that the motion needs **the affirmative vote of all members** and that removal needs **three quarters** of the members. On a council of **20**, every tally from **15** to **19** in favour passes under one paragraph and fails under the other. A [Lean proof](MadisonLaw/Governance.lean) checks the arithmetic. The rules don't say which paragraph governs.

This project audits the **Madison General Ordinances** (MGO) of Madison, Wisconsin . It checks every cross-reference in the code against the headings the code actually prints, and checks the code's legislative history against the City's Legistar records. It checks every number the code writes twice ("thirty (30)") and every fine range it states. It also models a few rules exactly enough for Lean to prove what follows from their numbers. The has **99** entries: **90** confirmed by hand and **9** plausible. **58** of the confirmed entries are still in the current text.

## Reproduce the checks

Install the Lean version in [`lean-toolchain`](lean-toolchain) with [elan](https://github.com/leanprover/elan), then run from the repository root:

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q tools
python3 tools/build.py --check
lake build
```

`build.py --check` regenerates every result and every generated Lean file from the committed `data/` and fails on any difference. `lake build` checks the inventory, reference, subsection, title, drafting and catalogue proofs and the four hand-written models. No Mathlib is needed. To rebuild `data/` from the source text you need the Municode PDF, which this repository may not redistribute. Download it yourself and see [notes/inventory.md](notes/inventory.md#updating-to-a-new-edition).

**What a proof establishes.** Lean can establish that a number is absent from the frozen heading list, that a heading is marked repealed, or that a vote threshold follows from a stated rule. A person still has to check the source edition, read the words, and decide what applies. This is an independent research repository, not an official copy of any ordinance, and not legal advice.

## References

1. City of Madison, *Madison General Ordinances*, Revision 27 publication PDF (codified through ORD-26-00022, May 2026). Obtained with the "Download publication PDF" button of the Municode Library; served as `Madison, WI Code of Ordinances.pdf`, 2,822 pages, SHA-256 `dc0fc341d00416be7df57438506db3c9743cf96b07edfe43c9bfdcc4b2818643`. Edition page: <https://library.municode.com/wi/madison/codes/code_of_ordinances/495762>
2. City of Madison, *Code of Ordinances*, current online edition (Revision 28, Supplement 3, codified through ORD-26-00040), used to re-check every finding: <https://library.municode.com/wi/madison/codes/code_of_ordinances>
3. City of Madison, Office of the City Attorney, ordinances page (names CivicPlus as publisher): <https://www.cityofmadison.com/attorney>
4. CivicPlus, *Terms of Use*, last revised March 20, 2026: <https://www.civicplus.help/legal-center/docs/civicplus-terms-of-use>
5. City of Madison, Legistar legislative records and the Legistar Web API (client `madison`): <https://madison.legistar.com/Legislation.aspx>, <https://webapi.legistar.com/Home/Examples>
6. 2025 City Attorney Revisor's Ordinance, ORD-25-00076 (Legistar matter 99045): <https://webapi.legistar.com/v1/madison/matters/99045>
7. Wisconsin Statutes §§ 17.12, 62.09, 62.11 and 66.0101, Wisconsin Legislative Reference Bureau: <https://docs.legis.wisconsin.gov/document/statutes/17.12>, <https://docs.legis.wisconsin.gov/document/statutes/62.09>, <https://docs.legis.wisconsin.gov/document/statutes/62.11>, <https://docs.legis.wisconsin.gov/document/statutes/66.0101>
8. City of Madison, Building Inspection, "Heating and Cold Weather": <https://www.cityofmadison.com/dpced/building-inspection/home-property/rental-housing/common-code-violations/heating-and-cold>
9. City of Madison, "Sidewalks" (snow removal): <https://www.cityofmadison.com/live-work/winter/snow-removal/sidewalks>
10. The Lean theorem prover: <https://lean-lang.org>
11. H. Vassilev, *lean-montreal-law*, the Montréal audit this project follows: <https://github.com/hristovassilev/lean-montreal-law>
12. Report for lawyers and lawmakers (this repository): [report/madison-lean-report.pdf](report/madison-lean-report.pdf)
