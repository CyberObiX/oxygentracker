# OxygenTracker

A small tool that helps a family in an emergency find where an
oxygen cylinder is in stock — or where an empty cylinder can be
refilled — before they set off.

## The problem

During emergencies, oxygen cylinders run out and nobody knows where
a refill exists. Families phone hospital after hospital and gas
supplier after gas supplier asking the same question: "Do you have
oxygen?" There is no public, live list of cylinder or refill
availability to check first, so people lose precious time driving to
places that are already empty.

This tool shows how such a search would work: pick the cylinder size
you need (small 5 L, medium 10 L, or large 40 L), the area, how far
you can travel, and how urgent it is, and it ranks the facilities in
range with a clear verdict for each — AVAILABLE, LOW, REFILL
AVAILABLE, or EMPTY — and explains every finding.

## What it checks

| Check | Why it matters |
| --- | --- |
| Cylinder size | Small (5 L), medium (10 L), or large (40 L) — each facility reports cylinders in stock of each size |
| Area | Only facilities in the chosen area are listed; the rest are counted, not hidden silently |
| Distance | Only facilities within the maximum distance are listed; the rest are counted, not hidden silently |
| Urgency | Critical means a cylinder is needed right now, so a refill-only facility does not count as usable; urgent and routine searches can also use a refill |
| Refill | A facility with no cylinder of the size needed but a refill service gets a REFILL AVAILABLE verdict — bring your own empty cylinder |

Ranking is transparent: **score = (cylinders of the requested size
× 5) − distance in km**, plus 5 when the facility also offers
refills. A facility with no cylinder of the requested size but a
refill service scores −20 − distance, plus a small urgency bonus (0
for critical, 5 for urgent, 10 for routine), so it always ranks
below every facility that has a cylinder in stock. A facility with
neither stock nor refills scores −50 − distance, so it always ranks
last. Among facilities with stock, more cylinders and a shorter
distance rank higher.

Verdicts:

- **AVAILABLE** — more than 2 cylinders of the requested size in
  stock.
- **LOW** — 1 or 2 cylinders of the requested size in stock; phone
  first before travelling.
- **REFILL AVAILABLE** — no cylinder of the requested size in stock,
  but the facility can refill an empty cylinder on site.
- **EMPTY** — no cylinder of the requested size in stock and no
  refill service.

## Install

No dependencies — Python 3.10+ standard library only.

```bash
git clone https://github.com/CyberObiX/oxygentracker.git
cd oxygentracker
```

## Run

**Command line — the built-in DEMO example (large cylinder within 50 km, critical):**

```bash
python cli.py --example
```

**Command line — your own search:**

```bash
python cli.py --size large --distance 50 --urgency critical
python cli.py --size small --area Keffi --distance 20
python cli.py --size medium --distance 100 --urgency routine
```

**Command line — interactive (prompts for everything):**

```bash
python cli.py
```

**Command line — JSON output:**

```bash
python cli.py --example --json
```

**Web UI:**

```bash
python app.py
# open http://127.0.0.1:8023
```

The web UI lets you search by area, size, distance and urgency, and
each facility name links to a detail view with its full stock,
refill service, contact and last-updated time.

## Example

```bash
$ python cli.py --example

Cylinder needed: Large cylinder (40 L) — in all areas, within 50 km, Critical — a cylinder is needed right now (DEMO data)
================================================================

[LOW] Unity Oxygen Depot (DEMO) — Keffi, 3 km away
  Cylinders of this size in stock: 2 | Small: 8 | Medium: 5 | Large: 2 | Refill: yes
  Contact (DEMO): 0800-111-0001 | Last updated: 28 Dec 2026, 14:10 WAT
  Score: 12 — Only 2 large cylinder(s) left at Unity Oxygen Depot (DEMO) (DEMO data) — stock is low, phone first before travelling.

[AVAILABLE] Lifeline Oxygen Hub (DEMO) — Abuja, 38 km away
  Cylinders of this size in stock: 4 | Small: 12 | Medium: 0 | Large: 4 | Refill: yes
  Contact (DEMO): 0800-111-0004 | Last updated: 28 Dec 2026, 14:02 WAT
  Score: -13 — 4 large cylinder(s) in stock at Lifeline Oxygen Hub (DEMO) (DEMO data).

[REFILL AVAILABLE] Sunrise Medical Gas (DEMO) — Keffi, 7 km away
  Cylinders of this size in stock: 0 | Small: 0 | Medium: 3 | Large: 0 | Refill: yes
  Contact (DEMO): 0800-111-0002 | Last updated: 28 Dec 2026, 13:45 WAT
  Score: -27 — No large cylinder in stock at Sunrise Medical Gas (DEMO) (DEMO data), but this facility can refill an empty cylinder on site — bring your own empty cylinder.

[EMPTY] Greenfield Gas Centre (DEMO) — Keffi, 12 km away
  Cylinders of this size in stock: 0 | Small: 1 | Medium: 0 | Large: 0 | Refill: no
  Contact (DEMO): 0800-111-0003 | Last updated: 28 Dec 2026, 11:20 WAT
  Score: -62 — No large cylinder in stock at Greenfield Gas Centre (DEMO) (DEMO data) and no refill service — this facility cannot help right now.

[REFILL AVAILABLE] Hopewell Gas Supply (DEMO) — Abuja, 45 km away
  Cylinders of this size in stock: 0 | Small: 0 | Medium: 0 | Large: 0 | Refill: yes
  Contact (DEMO): 0800-111-0005 | Last updated: 28 Dec 2026, 12:30 WAT
  Score: -65 — No large cylinder in stock at Hopewell Gas Supply (DEMO) (DEMO data), but this facility can refill an empty cylinder on site — bring your own empty cylinder.

2 of 5 facility(ies) in range can help for this urgency; 1 in range are empty; 3 DEMO facility(ies) are beyond the distance limit; 0 in other areas.

What to do:
  - This is DEMO data — these facilities are fictional and the cylinder counts are made up. It cannot confirm a real cylinder or refill.
  - In a real emergency, phone the facility first and confirm a cylinder or refill before travelling — and take an empty cylinder with you if you need a refill.
  - If no facility has a cylinder, widen the distance or try another area, and phone the nearest facilities directly.
```

All facility names, cylinder counts, contacts and distances in the
examples are fictional DEMO data. No real hospital, gas supplier or
organisation is named.

## Project structure

```
oxygentracker/
├── checker.py             # search engine (all logic lives here)
├── cli.py                 # command-line interface
├── app.py                 # web UI (stdlib http.server, port 8023)
├── tests/
│   └── test_checker.py
├── requirements.txt       # empty — standard library only
├── LICENSE
└── README.md
```

## Tests

```bash
python -m unittest discover -s tests -v
```

## What this cannot do

- **There is no live oxygen data source for this.** No public
  registry, API or government system publishes real-time oxygen
  cylinder or refill availability for Nigerian hospitals or gas
  suppliers, so this tool cannot query one. It searches only its
  own built-in list.
- **All data is fictional DEMO data.** The eight facilities, their
  names, cylinder counts, refill flags, contacts, distances and
  last-updated times were invented for this project so the search
  and ranking logic can be demonstrated and tested. No real
  hospital, gas supplier, person or organisation is named anywhere
  in this project.
- **It cannot confirm a real cylinder or refill.** An AVAILABLE
  verdict here means "available in the fictional demo data",
  nothing more. Cylinder stock changes minute by minute, and only
  the facility itself knows whether a cylinder is actually in
  stock or a refill is actually possible.
- **It cannot book, reserve or hold a cylinder**, and it cannot
  phone a facility for you. In a real emergency, phone the facility
  first and confirm a cylinder or refill before travelling.
- **Distances are demo figures**, not measured routes — they do not
  account for traffic, road conditions or how long the journey
  actually takes.
- **Last-updated times are demo figures too.** In a real system
  they would come from the facility's own stock reports; here they
  are fixed strings attached to made-up data.

## Notes and limits

- The ranking score is a simple, explained formula (cylinders × 5,
  minus distance, with a refill bonus) — it is a way to order a
  short demo list, not a medical triage decision. In a real
  emergency, the nearest facility with a confirmed cylinder matters
  more than any score.
- A critical search treats refill-only facilities as not usable,
  because a refill takes time a critical patient may not have. If
  you do have an empty cylinder and time to wait, run the search
  again as urgent or routine.
- Everything runs locally. Nothing you enter is sent anywhere.

## License

MIT — see [LICENSE](LICENSE).
