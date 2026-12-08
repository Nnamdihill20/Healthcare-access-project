# Data

| File | Contents |
|------|----------|
| `payer_endpoints.json` | Insurer FHIR provider-directory base URLs (public, no login) |
| `toy/` | Hand-built verification example used in report Section 5 |
| `DAC_PA_complete.csv.gz` | Complete Pennsylvania rows of the CMS Doctors and Clinicians file, all 31 columns (182,191 rows, 77,131 clinicians; pulled from the CMS Provider Data Catalog API on 2026-12-01) |
| `zip_centroids_PA.csv` | A latitude and longitude for each Pennsylvania ZIP code, used to place CMS practices on the statewide map (made by `scripts/make_zip_centroids.py` from the `zipcodes` package) |
| `county_outlines_PA.geojson` | County boundaries for Pennsylvania and its neighbors, drawn under every map (made by `scripts/make_county_outlines.py` from US Census county boundaries) |
| `clinicians_<STATES>.csv.gz` | Slim state subset of the CMS Doctors and Clinicians file (created by the script below) |

Provider data is fetched live (see the main README) and cached under
`.cache/`, which is not committed. Clinic schedules and waitlists are uploaded
by the user in the app; none are stored here.

## Adding an insurer

1. Find the insurer's "Provider Directory API" developer page.
2. Copy the FHIR R4 base URL (the address that `/metadata` is appended to).
3. Add `{"key": "...", "name": "...", "base_url": "..."}` to `payer_endpoints.json`.
   If the directory ignores searches by NPI (it returns unrelated providers),
   add `"search": "name"` so providers are looked up by name and then matched on NPI.
4. Confirm it on the app's Data Source Check page.

## CMS Doctors and Clinicians file

The national file (about 2.8 million rows, several hundred MB) is too large
for GitHub, which rejects files over 100 MB. Commit only a prepared subset:

```bash
python scripts/prepare_clinicians.py --download --states PA
```

This downloads the current file from CMS into `data/raw/` (git-ignored),
keeps the 16 columns the app uses for the chosen states, and writes
`data/clinicians_PA.csv.gz` (a few MB). The app then answers Medicare
lookups for those states from the local file instead of the CMS API.

Do not open the raw file in Excel and save it: Excel keeps at most 1,048,576
rows and silently drops the rest. The script warns if its input has exactly
that many rows.
