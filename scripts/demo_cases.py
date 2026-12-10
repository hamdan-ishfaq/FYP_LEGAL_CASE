"""Add three made-up sample cases with hearings and bench remarks, for demonstrating
Layer 2. Every title is marked SAMPLE; the people and numbers are invented.

    python scripts/demo_cases.py            # into data/workflow/cases.db
    python scripts/demo_cases.py --reset    # remove earlier SAMPLE cases first
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta

from fstlegal.workflow.store import CaseStore

CASES = [
    {
        "title": "SAMPLE: A. Khan v. Federation of Pakistan (Removal from service)",
        "number": "Appeal No. 101(R)CS/2026",
        "papers": (
            "The appellant, an Assistant (BS-16) in a federal ministry, was removed from "
            "service under the Civil Servants (Efficiency and Discipline) Rules, 2020 on a "
            "charge of absence from duty for 70 days. No regular inquiry was held; the "
            "authority dispensed with it. The departmental appeal was filed on time and "
            "rejected after 5 months. The appeal before the Tribunal was filed 40 days after "
            "the rejection."),
        "hearings": [
            (-12, "1. Was the authority right to dispense with a regular inquiry when the "
                  "appellant denied the charge?\n2. Is the appeal before the Tribunal within "
                  "time under section 4 of the Service Tribunals Act, 1973?"),
            (9, ""),
        ],
    },
    {
        "title": "SAMPLE: S. Bibi v. Federal Board of Revenue (Promotion)",
        "number": "Appeal No. 245(R)CS/2026",
        "papers": (
            "The appellant, an Inspector (BS-16), was superseded for promotion to BS-17. The "
            "Departmental Promotion Committee deferred her on the ground that her performance "
            "evaluation reports for two years were incomplete. Juniors were promoted."),
        "hearings": [
            (-20, "Bench asked whether deferment for incomplete PERs that were the "
                  "department's own fault can stand, and whether promotion is a vested right."),
            (3, ""),
        ],
    },
    {
        "title": "SAMPLE: M. Iqbal v. Pakistan Railways (Pension)",
        "number": "Appeal No. 318(R)CS/2026",
        "papers": (
            "The appellant retired as a Station Master. His pension was calculated without "
            "counting 6 years of service as a work-charged employee before regularisation."),
        "hearings": [(5, "")],
    },
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    store = CaseStore()
    if args.reset:
        with store._lock:
            store.con.execute("DELETE FROM cases WHERE title LIKE 'SAMPLE:%'")
    today = date.today()
    for c in CASES:
        cid = store.add_case(c["title"], c["number"], papers=c["papers"])
        for offset, remarks in c["hearings"]:
            store.add_hearing(cid, today + timedelta(days=offset), remarks)
    print(f"added {len(CASES)} sample cases")


if __name__ == "__main__":
    main()
