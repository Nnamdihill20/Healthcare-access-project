"""
Verification: the dataset preparation script and the local Medicare index.

Author: Ian DeGonia
"""

import importlib.util
from pathlib import Path

import pandas as pd

from healthcare_access.sources import cms_local

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare_clinicians.py"
HEADER = ("NPI,Ind_PAC_ID,Ind_enrl_ID,Provider Last Name,Provider First Name,Provider Middle Name,"
          "suff,gndr,Cred,Med_sch,Grd_yr,pri_spec,sec_spec_1,sec_spec_2,sec_spec_3,sec_spec_4,"
          "sec_spec_all,Telehlth,Facility Name,org_pac_id,num_org_mem,adr_ln_1,adr_ln_2,ln_2_sprs,"
          "City/Town,State,ZIP Code,Telephone Number,ind_assgn,grp_assgn,adrs_id\n")


def _row(npi, state, assgn):
    return (f"{npi},1,I1,DOE,JANE,,,F,MD,OTHER,2000,FAMILY PRACTICE,,,,,,,CLINIC,2,3,"
            f"1 MAIN ST,,,TOWN,{state},168011234,8145550000,{assgn},Y,X\n")


def _load_script():
    spec = importlib.util.spec_from_file_location("prepare_clinicians", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_prepare_filters_states_and_slims(tmp_path, monkeypatch):
    raw = tmp_path / "raw.csv"
    raw.write_text(HEADER + _row(1111111111, "PA", "M") + _row(1111111111, "PA", "Y")
                   + _row(2222222222, "NJ", "Y") + _row(3333333333, "OH", "M"))
    out = tmp_path / "clinicians_NJ_PA.csv.gz"
    _load_script().prepare(raw, ["pa", "NJ"], out, chunksize=2)   # chunking exercised
    slim = pd.read_csv(out, dtype=str, keep_default_na=False)
    assert set(slim["state"]) == {"PA", "NJ"}
    assert set(slim["zip"]) == {"16801"}
    assert "adrs_id" not in slim.columns

    monkeypatch.setattr(cms_local, "DATA_DIR", tmp_path)
    cms_local.load_index.cache_clear()
    try:
        status = cms_local.medicare_status(["1111111111", "2222222222", "3333333333"])
        # Telehlth is blank in these rows, so telehealth comes out False.
        assert status == {"1111111111": {"enrolled": True, "accepts_assignment": True,
                                         "telehealth": False},
                          "2222222222": {"enrolled": True, "accepts_assignment": True,
                                         "telehealth": False}}
        assert cms_local.covers("pa") and not cms_local.covers("OH")
    finally:
        cms_local.load_index.cache_clear()
