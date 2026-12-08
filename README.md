# Healthcare Access Project

A web application that helps patients find nearby providers who take their
insurance, and helps clinics schedule waitlists and plan where new sites
would close the largest access gaps. Every provider shown comes from live
public data; scheduling and planning run on the clinic's own uploaded data.

## Research Paper

The final report is in this repository: [docs/Project_2_DesignAnalysisAlgorithms.pdf](docs/Project_2_DesignAnalysisAlgorithms.pdf)
(also as a [Word file](docs/Project_2_DesignAnalysisAlgorithms.docx)).

Working copy on SharePoint: [Click Here](https://pennstateoffice365-my.sharepoint.com/:w:/g/personal/efl5205_psu_edu/IQDeioyZ4H0nTIs9vp0r6wu7AWp1lavfdrtwfTYTNQnN1wQ?e=rAbxPT)

> [!NOTE]
> Must be signed in to a Pennsylvania State University account to read

## Team

| Member | Responsibilities |
|--------|------------------|
| Ian DeGonia | Provider search (k-nearest with a bounded heap) and the Find a provider page; the live data sources (NPI Registry, CMS, Independence Blue Cross directory, Census Geocoder); affordability and telehealth filters; directions links and the printable PDF; Render deployment |
| Nnamdi Hill | Appointment scheduling (greedy and Hungarian) and the Schedule a waitlist page; CSV input validation and the Profile a CSV file page; visual design and background; GitHub repository |
| Ethan Lawrence | Site planning (farthest-first k-center and the exhaustive check), the Plan new clinic sites and Pennsylvania pages, and the affordable-access gap analysis; specialty matching; manual verification of the algorithms; report editing and layout; demo video |

## Features

| Page | What it does | Algorithm |
|------|--------------|-----------|
| Find a provider | Real providers near an address that accept the chosen insurance, with credential, gender, phone and links to driving and bus/train directions, on an interactive map. Filters for clinicians who accept Medicare's approved amount as full payment (no balance billing) and for telehealth, from the CMS file. Results download as CSV or as a printable PDF | k-nearest selection with a bounded heap, O(n log k) |
| Schedule a waitlist | Assigns a waitlist to open slots, minimizing urgency-weighted wait + travel; charts greedy against optimal and draws the schedule as a timeline | Greedy baseline, O(n log n + n·m); optimal Hungarian assignment, O(n²(m+n)) |
| Plan new clinic sites | Picks k new sites that shorten the longest trip any patient makes; colors patients by trip length before and after, shows each site's reach, a heatmap of long trips, and a curve of trip length against number of sites. Includes a central Pennsylvania sample built from real ZIP codes and CMS practices | Farthest-first k-center, 2-approximation, O(n(\|E\|+k)) |
| Pennsylvania's clinicians | Statewide statistics by specialty and town from the CMS file, a statewide map, and the residential ZIP codes farthest from a chosen specialty with where k new practices would help most. An affordable-access view counts only clinicians who accept Medicare's approved amount and shows how much farther that care is | Grouped single pass, O(r); farthest-first over ZIP code centroids |
| How the algorithms work | Replays greedy against optimal on a cost matrix one decision at a time, steps through farthest-first against the exhaustive optimum, and times both schedulers with a fitted growth exponent | Exhaustive k-center for comparison, O(C(n,k)·n·k) |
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
directory are offered; check them on the Check data sources page. Plans without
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
│   ├── insights.py                 Statewide statistics and specialty gaps (shared by page and API)
│   ├── demo.py                     Random instances and timing for the visualizer page
│   ├── summary_pdf.py              Printable provider summary
│   ├── directions.py               Google Maps directions links
│   └── ui.py                       Shared styling and map helpers
├── scripts/
│   ├── prepare_clinicians.py       Shrinks the CMS national file to committable state subsets
│   ├── make_zip_centroids.py       ZIP code positions for the statewide map
│   └── make_county_outlines.py     County boundaries drawn under every map
├── data/
│   ├── payer_endpoints.json        Insurer directory endpoints
│   ├── clinicians_<STATES>.csv.gz  Prepared CMS subset (see data/README.md)
│   ├── zip_centroids_PA.csv        A position for every Pennsylvania ZIP code
│   ├── county_outlines_PA.geojson  County boundaries for the maps
│   └── toy/                        Hand-traced verification example
├── tests/                          pytest verification suite
├── docs/                           Final report (PDF and Word) and report notes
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

## Deploy on Render

`render.yaml` describes one free Render web service that runs the Streamlit
app. In the Render dashboard choose **New > Blueprint**, pick this repository
and confirm. Render installs `requirements.txt` and starts Streamlit on the
port it assigns; no API keys or secrets are needed. Pushes to `main` redeploy
automatically. Free services sleep after 15 minutes without visitors, so the
first page load after that takes about a minute.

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
tests every response parser against recorded response shapes. It also runs
every page headless with Streamlit's test harness, with the live sources
replaced by fixed stand-ins, so the whole suite works offline.

## Deliverables checklist

- [x] Source code with design and implementation comments
- [x] Web interface runs locally
- [x] Report (`docs/Project_2_DesignAnalysisAlgorithms.pdf`): all eight sections complete
- [ ] Demonstration video (1–2 minutes), linked below
- [ ] Repository **public**, checked from a signed-out browser before submission

**Video:** see [video/README.md](video/README.md)
