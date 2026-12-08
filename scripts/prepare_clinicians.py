"""
Prepare the CMS Doctors and Clinicians National Downloadable File for the app.

The national file is about 2.8 million rows and several hundred MB, beyond
GitHub's 100 MB per-file limit. This script reduces it to the columns the app
uses, keeps only the requested states, and writes a gzip-compressed CSV small
enough to commit (Pennsylvania is a few MB).

Usage
-----
    # download the current file from CMS, keep Pennsylvania
    python scripts/prepare_clinicians.py --download --states PA

    # or use a copy you already have
    python scripts/prepare_clinicians.py --input path/to/DAC_NationalDownloadableFile.csv --states PA NJ

Output: data/clinicians_<STATES>.csv.gz  (read by sources/cms_local.py)

Do not open the raw file in Excel and re-save it: Excel keeps at most
1,048,576 rows and silently drops the rest.

Author: Ian DeGonia
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import requests

REPO = Path(__file__).resolve().parents[1]
RAW_DIR = REPO / "data" / "raw"
METASTORE = ("https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/"
             "mj5m-pzi6?show-reference-ids")
EXCEL_ROW_LIMIT = 1_048_576          # header + 1,048,575 data rows

# Raw column -> slim column. Raw headers are matched case-insensitively. These
# 16 are everything the app reads; the other 15 (school, graduation year,
# PAC ids, ...) are dropped, which is most of the size saving.
KEEP = {
    "npi": "npi",
    "provider last name": "last_name",
    "provider first name": "first_name",
    "cred": "credential",
    "pri_spec": "primary_specialty",
    "sec_spec_all": "secondary_specialties",
    "telehlth": "telehealth",
    "facility name": "facility",
    "adr_ln_1": "address",
    "adr_ln_2": "address_2",
    "city/town": "city",
    "state": "state",
    "zip code": "zip",
    "telephone number": "phone",
    "ind_assgn": "ind_assgn",
    "grp_assgn": "grp_assgn",
}


def download(dest_dir: Path) -> Path:
    """Find the current download URL through the CMS metastore and stream the
    file to disk in 1 MB chunks (it never sits in memory)."""
    meta = requests.get(METASTORE, timeout=60).json()
    dist = meta["distribution"][0]
    url = (dist.get("data") or dist)["downloadURL"]   # shape differs with show-reference-ids
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / "DAC_NationalDownloadableFile.csv"
    print(f"Downloading {url}")
    with requests.get(url, stream=True, timeout=600) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        done = 0
        with open(dest, "wb") as fh:
            for chunk in resp.iter_content(1 << 20):
                fh.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r  {done / total:6.1%}", end="", flush=True)
    print()
    return dest


def prepare(src: Path, states: list[str], out: Path, chunksize: int = 200_000) -> None:
    """Stream ``src`` in chunks, keep KEEP columns and ``states``, write gzip CSV.
    Memory use is bounded by one chunk, so the full national file is fine."""
    states = [s.upper() for s in states]
    rows_in = 0
    parts = []
    for chunk in pd.read_csv(src, dtype=str, keep_default_na=False, chunksize=chunksize):
        rows_in += len(chunk)
        chunk.columns = [c.strip().lower() for c in chunk.columns]
        missing = [c for c in KEEP if c not in chunk.columns]
        if missing:
            sys.exit(f"Unexpected file format; missing columns: {missing}")
        # Filter to the requested states before keeping the chunk, so memory only
        # ever holds one raw chunk plus the (much smaller) filtered rows.
        chunk = chunk[chunk["state"].str.upper().isin(states)]
        parts.append(chunk[list(KEEP)].rename(columns=KEEP))

    # Dropping 15 columns makes some rows identical (same clinician, address
    # and flags, different PAC ids), so duplicates are removed after the cut.
    slim = pd.concat(parts, ignore_index=True).drop_duplicates()
    slim["zip"] = slim["zip"].str[:5]
    out.parent.mkdir(parents=True, exist_ok=True)
    slim.to_csv(out, index=False, compression="gzip")

    print(f"Read {rows_in:,} rows; kept {len(slim):,} rows / "
          f"{slim['npi'].nunique():,} clinicians in {', '.join(states)}")
    print(f"Wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")
    # Exactly Excel's limit is almost never a coincidence: the file was opened
    # and saved in Excel, which silently drops every row past 1,048,576.
    if rows_in + 1 == EXCEL_ROW_LIMIT:
        print("WARNING: the input has exactly Excel's row limit. It was probably "
              "saved from Excel and is missing rows; use --download instead.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", type=Path, help="existing national CSV")
    src.add_argument("--download", action="store_true", help="download the current file from CMS")
    ap.add_argument("--states", nargs="+", required=True, help="two-letter state codes, e.g. PA NJ")
    args = ap.parse_args()

    path = download(RAW_DIR) if args.download else args.input
    out = REPO / "data" / f"clinicians_{'_'.join(sorted(s.upper() for s in args.states))}.csv.gz"
    prepare(path, args.states, out)


if __name__ == "__main__":
    main()
