# Healthcare Access Project

A web application that helps patients find nearby providers who take their
insurance, and helps clinics schedule waitlists and plan where new sites
would close the largest access gaps. Every provider shown comes from live
public data; scheduling and planning run on the clinic's own uploaded data.

## Research Paper

[Click Here](https://pennstateoffice365-my.sharepoint.com/:w:/g/personal/efl5205_psu_edu/IQDeioyZ4H0nTIs9vp0r6wu7AWp1lavfdrtwfTYTNQnN1wQ?e=rAbxPT)

> [!NOTE]
> Must be signed in to a Pennsylvania State University account to read

## Team

| Member | Responsibilities |
|--------|------------------|
| Ian DeGonia | _TBD_ |
| Nnamdi Hill | _TBD_ |
| Ethan Lawrence | _TBD_ |

## Features

| Page | What it does | Algorithm |
|------|--------------|-----------|
| Find a provider | Real providers near an address that accept the chosen insurance, with credential, gender, phone and links to driving and bus/train directions, on an interactive map | k-nearest selection with a bounded heap, O(n log k) |
| Schedule a waitlist | Assigns a waitlist to open slots, minimizing urgency-weighted wait + travel; charts greedy against optimal and draws the schedule as a timeline | Greedy baseline, O(n log n + n·m); optimal Hungarian assignment, O(n²(m+n)) |
| Plan new clinic sites | Picks k new sites that shorten the longest trip any patient makes, with a curve of trip length against number of sites | Farthest-first k-center, 2-approximation, O(n(\|E\|+k)) |
| Pennsylvania's clinicians | Statewide statistics by specialty and town from the CMS file, including towns where a specialty is missing | Grouped single pass, O(r) |
| Profile a CSV file | Profiles any healthcare CSV and shows which pages it can feed | Single-pass column profiling, O(r·c) |
| Check data sources | Confirms each live source answers from this machine | — |

The same functions are available as a REST API (see below).

## Live data sources (free, no API keys)

| Source | Used for |
|--------|----------|
| [CMS NPPES NPI Registry](https://npiregistry.cms.hhs.gov/api-page) | Providers by ZIP and specialty |
| [CMS Doctors and Clinicians](https://data.cms.gov/provider-data/dataset/mj5m-pzi6) | Medicare enrollment |
| Insurer FHIR provider directories (CMS-9115-F, Da Vinci PDex Plan-Net) | Whether an insurer's network includes a provider |
| [US Census Geocoder](https://geocoding.geo.census.gov/geocoder/) | Address → coordinates |

Insurers are listed in `data/payer_endpoints.json`. The current list is
Independence Blue Cross (southeastern Pennsylvania), checked by provider name
because its directory ignores NPI searches. Only insurers with a working public
directory are offered; check them on the Data Source Check page. Plans without
a public directory are not shown, rather than guessed.

## Repository layout

```
Healthcare-access-project/
├── app.py                          Streamlit entry point and navigation
├── pages/                          One file per web page
├── api/main.py                     REST API (FastAPI)
├── .streamlit/config.toml          Theme
├── src/healthcare_access/
│   ├── models.py                   Provider, Patient, Slot, Assignment
│   ├── algorithms/                 geo, cost, provider_search, batch_scheduler, access_gaps
│   ├── sources/                    npi_registry, cms_medicare, plannet, geocode, http (cached)
│   ├── pipeline.py                 Live lookup: NPI → geocode → Medicare → insurer
│   ├── data_loader.py              Validated CSV input
│   ├── dataset_scanner.py          CSV profiling
│   ├── insights.py                 Statewide statistics (shared by page and API)
│   └── ui.py                       Shared page helpers
├── scripts/prepare_clinicians.py   Shrinks the CMS national file to committable state subsets
├── data/
│   ├── payer_endpoints.json        Insurer directory endpoints
│   ├── clinicians_<STATES>.csv.gz  Prepared CMS subset (see data/README.md)
│   └── toy/                        Hand-traced verification example
├── tests/                          pytest verification suite
├── docs/REPORT.md                  Project report
└── video/                          Demonstration video link
```

## Setup

Requires Python 3.10 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
```

## Run

```bash
streamlit run app.py
```

Opens at <http://localhost:8501>.

Optional, recommended: prepare a local Medicare file for your state(s)
(see `data/README.md`):

```bash
python scripts/prepare_clinicians.py --download --states PA
```

## REST API

```bash
uvicorn api.main:app --reload
```

Interactive documentation: <http://127.0.0.1:8000/docs>

| Method | Path | Returns |
|--------|------|---------|
| GET | `/health` | Status, local Medicare states, configured insurers |
| GET | `/insurances` | Insurance keys the API can verify |
| GET | `/providers/search?street=&city=&state=&zip=&insurance=&specialty=&max_km=&k=` | Nearest in-network providers (live data) |
| GET | `/medicare/{npi}` | Medicare enrollment and assignment for one clinician |
| POST | `/schedule` | Greedy and/or optimal schedule for a JSON waitlist |
| POST | `/gaps` | Proposed sites and trip length for each number of sites |
| GET | `/insights/pa?specialty=` | Pennsylvania clinician statistics |

## Verify

```bash
pytest
```

The suite checks each algorithm against brute force on randomly generated
small instances, reproduces the hand-traced toy example in `data/toy/`, and
tests every response parser against recorded response shapes.

## Deliverables checklist

- [ ] Source code with design and implementation comments
- [ ] Web interface runs locally
- [ ] Report (`docs/REPORT.md`): all eight sections complete
- [ ] Demonstration video (1–2 minutes), linked below
- [ ] Repository **public**, checked from a signed-out browser before submission

**Video:** _link TBD_
