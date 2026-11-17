"""Fallback labeled dataset, so nobody is ever blocked on the PUMS download.

Goes through the same schema and engine as the real data will, so swapping
PUMS in later changes the source and nothing else.

Usage:  python3 -m scripts.make_synthetic --n 400 --out data/synthetic.csv
"""
import argparse, json, random, sys
import pandas as pd
from src.schema import HouseholdProfile, Person
from src.engine import determine, PROGRAMS


def sample(rng) -> HouseholdProfile:
    # Seniors and disabled adults included, or SSI is never observed at all.
    kind = rng.choices(["working", "senior", "disabled"], [0.70, 0.18, 0.12])[0]
    n_ad = rng.choices([1, 2], [0.58, 0.42])[0]
    n_kid = rng.choices([0, 1, 2, 3], [0.42, 0.24, 0.21, 0.13])[0]

    if kind == "senior":
        ages, inc = [rng.randint(65, 86) for _ in range(n_ad)], rng.choice(
            [0, rng.randint(0, 14000), rng.randint(14000, 40000)])
        ss, dis = rng.randint(9000, 24000), False
    elif kind == "disabled":
        ages, inc = [rng.randint(22, 62) for _ in range(n_ad)], rng.randint(0, 20000)
        ss, dis = rng.randint(0, 11000), True
    else:
        ages = [rng.randint(19, 64) for _ in range(n_ad)]
        inc = int(rng.choices(
            [rng.uniform(0, 15000), rng.uniform(15000, 35000),
             rng.uniform(35000, 70000), rng.uniform(70000, 140000)],
            [0.26, 0.30, 0.26, 0.18])[0])
        ss, dis = 0, False

    adults = [Person(age=a,
                     employment_income=inc if i == 0 else 0,
                     social_security=ss if i == 0 else 0,
                     is_disabled=dis and i == 0) for i, a in enumerate(ages)]
    kids = [Person(age=rng.randint(0, 18)) for _ in range(n_kid)]
    return HouseholdProfile(adults=adults, children=kids,
                            is_married=(n_ad == 2 and rng.random() < 0.8),
                            rent=rng.choice([0, rng.randint(9000, 30000)]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--out", default="data/synthetic.csv")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    rng, rows, skipped = random.Random(a.seed), [], 0
    for i in range(a.n):
        p = sample(rng)
        if not p.complete():
            skipped += 1
            continue
        d = determine(p)
        r = {"household_id": i, "source": "synthetic",
             "n_adults": len(p.adults), "n_children": len(p.children),
             "adult_ages": json.dumps([x.age for x in p.adults]),
             "child_ages": json.dumps([x.age for x in p.children]),
             "total_income": sum(x.employment_income for x in p.adults),
             "social_security": sum(x.social_security for x in p.adults),
             "any_disabled": int(any(x.is_disabled for x in p.adults)),
             "is_married": int(p.is_married), "rent": p.rent}
        for prog in PROGRAMS:
            r[f"amt_{prog}"] = d.amounts.get(prog)
            r[f"elig_{prog}"] = int(d.eligible[prog]) if prog in d.eligible else None
        rows.append(r)
        if (i + 1) % 100 == 0:
            print(f"  {i+1}/{a.n}", file=sys.stderr, flush=True)

    df = pd.DataFrame(rows)
    df.to_csv(a.out, index=False)
    print(f"\nwrote {len(df)} -> {a.out}  (skipped {skipped} invalid)\n")
    print("eligibility rate:")
    for prog in PROGRAMS:
        c = f"elig_{prog}"
        if c in df:
            print(f"  {prog:20s} {df[c].mean():6.1%}")
    n = df[[f'elig_{p}' for p in PROGRAMS]].sum(axis=1)
    print(f"\nprograms/household: mean {n.mean():.2f}  max {n.max()}")
    print(f"eligible for nothing: {(n==0).mean():.1%}")


if __name__ == "__main__":
    main()
