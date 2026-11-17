"""ACS PUMS -> HouseholdProfile.  *** THIS FILE IS YOURS TO WRITE. ***

Download (New York, 1-year):
    https://www2.census.gov/programs-surveys/acs/data/pums/2023/1-Year/
      csv_hny.zip   household records
      csv_pny.zip   person records
Join on SERIALNO. Filter ST == 36.

-------------------------------------------------------------------------
VARIABLE MAP  (PUMS -> HouseholdProfile)
-------------------------------------------------------------------------
Household file
    SERIALNO    join key
    ST          36 = New York                      -> state
    NP          number of persons                  (sanity-check your join)
    ADJINC      income adjustment factor           -> SEE TRAP 2
    TEN         tenure, 3 = rented                 -> rent applies
    GRNTP       gross monthly rent                 -> rent (x12 for annual)
    TYPEHUGQ    1 = housing unit                   -> SEE TRAP 4
    WGTP        household weight                   -> SEE TRAP 5

Person file
    SERIALNO    join key
    SPORDER     person number within household
    AGEP        age                                -> Person.age
    WAGP        wages, past 12 months              -> Person.employment_income
    SEMP        self-employment income             -> Person.self_employment_income
    SSP         social security income             -> Person.social_security
    DIS         1 = with a disability              -> Person.is_disabled
    MAR         1 = married                        -> HouseholdProfile.is_married
    RELSHIPP    relationship to reference person   -> adults vs children, units
    SSIP        SSI amount received                -> SEE TRAP 1 (DO NOT USE)
    PAP         public assistance received         -> SEE TRAP 1 (DO NOT USE)

-------------------------------------------------------------------------
TRAPS.  Each one has silently ruined somebody's results before.
-------------------------------------------------------------------------
TRAP 1 — LABEL LEAKAGE.  SSIP and PAP are amounts of SSI and public
    assistance the household ALREADY RECEIVES. Feed them in as income while
    predicting SSI or TANF eligibility and your model learns "this household
    gets SSI because it gets SSI." Scores look great; the model is worthless.
    Drop both from every feature set. Mention this in the presentation —
    noticing it is the kind of thing that reads as careful.

TRAP 2 — INCOME IS NOT IN TODAY'S DOLLARS.  PUMS income covers the 12 months
    before the interview, spread across two calendar years. ADJINC converts
    to constant dollars; it is an integer scaled by 1e6, so the adjustment is
    `income * ADJINC / 1_000_000`. Skip it and every income is wrong by a few
    percent in a way nobody will spot.

TRAP 3 — THERE ARE NO TAX UNITS IN PUMS.  PolicyEngine needs tax units and
    SPM units; PUMS gives you a household and relationship codes. You must
    infer them from RELSHIPP and MAR. This is genuinely ambiguous for
    multigenerational and unrelated-roommate households, which are common in
    NYC. Decide a rule, write it down, and report how many households you
    had to guess on. "We used this rule and it was ambiguous for 8%" is a
    good answer; silence is not.

TRAP 4 — GROUP QUARTERS.  TYPEHUGQ != 1 means dorms, nursing homes,
    correctional facilities. Household-based eligibility does not apply.
    Filter them out and say how many you dropped.

TRAP 5 — WEIGHTS.  WGTP says how many real households each record stands for.
    Unweighted, your sample is not representative of New York. For a test set
    you may sample proportional to WGTP, or report unweighted and say so.
    Do not quietly ignore it.

TRAP 6 — CHILD CUTOFF.  HouseholdProfile puts anyone 19+ in `adults`.
    AGEP >= 19 goes to adults even if RELSHIPP says they are a child of the
    reference person. The validator in schema.py will catch you.

-------------------------------------------------------------------------
WHAT TO BUILD
-------------------------------------------------------------------------
1. load_pums(hh_csv, person_csv) -> pandas.DataFrame   (joined, filtered)
2. row_to_profile(household_rows) -> HouseholdProfile
3. A validation pass: run .errors() on every profile, count and categorise
   failures. Expect real failures — that is the data being real.
4. Hand-check TWENTY households against the raw CSV before trusting any of it.

Then: scripts/label.py runs profiles through src.engine.determine and writes
the labeled set, exactly as the synthetic generator does.
"""
from .schema import HouseholdProfile, Person  # noqa: F401
import pandas as pd  # noqa: F401


def load_pums(household_csv: str, person_csv: str) -> "pd.DataFrame":
    raise NotImplementedError("yours")


def row_to_profile(household_rows) -> HouseholdProfile:
    raise NotImplementedError("yours")
