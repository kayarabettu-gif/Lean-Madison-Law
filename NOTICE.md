# Sources, terms and reuse

Feel free to reuse anything in this repository: code, derived data, notes and the report. It is all under the [MIT licence](LICENSE); just keep the licence notice and cite the project:

> Bhuvanesh S K, *lean-madison-law: Formalization of Madison's ordinances with a Lean proof*, 2026.

The licence covers this project's own work. The ordinances, statutes, Legistar records and City web pages it cites stay with their publishers, as described below.

## Madison General Ordinances (Municode / CivicPlus)

The City Attorney's [ordinances page](https://www.cityofmadison.com/attorney) says that "Madison's Code of Ordinances is published online by a third-party vendor, CivicPlus", and links to [library.municode.com/wi/madison](https://library.municode.com/wi/madison/codes/code_of_ordinances). CivicPlus owns Municode, so the City and the vendor point to one publication, not two editions.

**What the terms say.** The [CivicPlus Terms of Use](https://www.civicplus.help/legal-center/docs/civicplus-terms-of-use), "Last Revised: March 20, 2026" and read on December 8, 2026, govern the Municode Library. The provisions that shaped this project:

- **s. 7, Prohibited Use.** No automated system that sends more requests than a person using a browser could. No access "by any means other than through the interface that is provided by CivicPlus". No distributing or making Site Content available to a third party.
- **s. 8, AI Training Restrictions; No Automated Scraping.** The section defines "AI Training Purposes" broadly. The definition covers grounding, retrieval augmentation, testing, benchmarking and evaluating with any AI or "algorithmic" system. It applies to data obtained "from the Site, any Solution, any API, any export". Under s. 8(c), rights to public records arise "under applicable law and from the relevant Authority, not from CivicPlus".
- **s. 14.** Liquidated damages of $0.25 per page apply above 1,000 page requests in 24 hours.

**What is redistributed.** Nothing from Municode is redistributed verbatim. `data/raw/` is listed in [`.gitignore`](.gitignore). The repository commits only derived structural data: section numbers, headings, status markers (repealed / reserved), PDF page numbers, extracted citation strings with their positions, enactment numbers and dates from history notes, and counts. Short headings are reproduced as identifiers. Anyone re-running the extractor must obtain the PDF from Municode themselves and accept its terms; see [`tools/fetch_municode.py`](tools/fetch_municode.py).

**Use of s. 8 is the project owner's decision.** The s. 8 definitions are broad enough that a reader could argue an automated audit is an "algorithmic" evaluation. The project owner was told this before the PDF was downloaded and chose to proceed. Anyone who wants to avoid the question can ask the City Clerk or City Attorney for the ordinance text under Wisconsin's public-records law (Wis. Stat. §§ 19.31–19.39), which s. 8(c) expressly leaves to the City.

## Legistar (Granicus)

Legislative records come from the public [Legistar Web API](https://webapi.legistar.com/Home/Examples) for client `madison`. It required no token. Requests were throttled and cached. The repository commits the derived catalogue in `data/catalogue.csv`. Raw JSON responses stay in the gitignored cache. Legistar records are public records of the City of Madison. Granicus does not endorse this project.

## Wisconsin Statutes

Statutory text is cited from the Legislative Reference Bureau's [docs.legis.wisconsin.gov](https://docs.legis.wisconsin.gov/statutes/statutes). Only section numbers, short quotations and numerical thresholds are reproduced.

## No endorsement, no legal advice

This is an independent research repository. It is not an official or certified copy of any ordinance, and nothing in it is legal advice. The City of Madison, CivicPlus, Municode and Granicus do not endorse it.

The structural method credits [Lean Canadian Law](https://github.com/richardsondx/lean-canadian-law) and [Lean US Law](https://github.com/lexifina/lean-us-law). This implementation is independent.
