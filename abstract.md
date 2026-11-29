# SER 2027 abstract (draft, v0.3)

**Summary**: Draft poster abstract for the 12th SER World Conference on Ecological Restoration, Lisbon, 30 August to 3 September 2027, thematic series "Lands in Motion".
**Last updated**: 2026-11-29

---

Submission window: 3 December 2026 to 29 January 2027 (ser2027.org). The word limit is not published yet; this draft is 315 words. Check it against the call when it opens.

**Title**: Who comes back to the Côa? Rabbits, wildcats and beavers: an open connectivity screen for rewilding in northern Portugal

**Format**: Poster. **Series**: Lands in Motion.

**Author**: Linda Angulo Lopez, Rewilding Portugal. ORCID 0009-0009-5689-7148.

## Abstract

The European rabbit is the keystone prey of the Iberian Peninsula and Endangered in its native range; the European wildcat depends on it. We asked whether the rabbit can be restored inside the corridors the wildcat already uses in the Greater Côa Valley, northern Portugal, a rewilding landscape whose river stayed free-flowing after a 1995 civic campaign, "As gravuras não sabem nadar", stopped a dam to save its Palaeolithic rock art. We tested three hypotheses from a published synthesis: rabbits follow the grazing mosaic (H1), wildcat habitat tracks rabbit habitat (H2), and fire resets the rabbit mosaic (H3). An open, laptop-scale workflow (10,230 km², ten focal species, circuit theory in pure Python, with penalties for fire, field-recorded barriers and two UNESCO areas) gave the land corridors of the species group that includes the wildcat. We screened rabbit habitat as scrub-pasture mosaic from ESA WorldCover, not burned since 2023 and away from roads, and kept only blocks inside the top third of those corridors. Rabbit mosaic covers 4,410 km², but only 1,045 km² of it lies inside the corridors, in ten priority survey blocks, and 87% of that is on hunting land. Recent fire removed little habitat, so H3 cannot yet be tested. GBIF holds no wildcat record in the study area. At the Iberian scale, the study area is a crossroads of two transboundary axes, the Sistema Central and the Douro canyons. Natura 2000 holds only 12% of the wildcat's top corridors, so restoration on hunting land between sites, beside Serra da Estrela and Malcata, is what joins the network; the model still stops at the border. The same open data can feed a stream-reach model for the European beaver, which returned to Portugal from Spain in 2025: 2,667 km of streams could hold beaver dams, but hydropower dams leave only 42 km of them reachable along the river from the records, so dam analogues and overland routes matter. We propose a rabbit baseline run with hunters, neutering of domestic cats and mesopredator monitoring before any rabbit release, camera traps on a 5 km grid to test H2, and extending the model into Spain. Which predators will the next chapter of the Côa include, and who decides?

**Keywords**: rewilding; European rabbit; European wildcat; mesopredators; ecological connectivity; circuit theory; hunting land; Natura 2000; Iberian connectivity; transboundary conservation; European beaver; beaver dam analogues; river restoration; open science; Portugal

## Notes on this version

- v0.3 (29 Nov): new title, "Who comes back to the Côa?", with the beaver in the subtitle. two sentences on the beaver reach screen (map 3, `scripts/beaver_reaches.py`). The draft is now 367 words: recount against the limit when the call opens on 3 Dec, and cut the beaver sentence first if it is over.

- Narrowed from v0.1 to the rabbit and the wildcat, after the review in PR #2 (`notes-vr.md`); the drawings and the other species of v0.1 are out. New title without "free-flowing river" (6 Nov).
- The rabbit's status follows the IUCN Red List assessment of 2019 (Villafuerte and Delibes-Mateos, e.T41291A45189779), which lists it as Endangered; the earlier listing (2008) was Near Threatened.
- Every figure is the one printed by `scripts/poster.py`. The rock-art core is not claimed as a wildcat corridor: only 5.8% of it lies in the top third of the land current.
- British spelling. The reviewer's version of 6 Nov, with their questions, is in the git history (merge c802691).
