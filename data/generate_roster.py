"""
generate_roster.py: builds data/roster.csv (2 weeks of synthetic shifts).

How to run it (from the project folder):
    python3 data/generate_roster.py

What it does, in plain English:
  - For each of the 14 days, and each of the 3 shifts (Morning, Afternoon, Night),
    it lists 3 engineers for each of the 12 resolver teams,
    plus 1 shift team lead and 1 human dispatcher for the whole desk.
  - Every person is made up. Names are built by pairing a first name with a
    last name from the lists below, so there is no randomness: re-running the
    script always produces exactly the same file.
  - Uses only Python's built-in libraries (csv, datetime, pathlib).
"""

import csv
from datetime import date, timedelta
from pathlib import Path

# ---------- Settings (change these to reshape the roster) ----------
START_DATE = date(2026, 12, 14)   # a Monday
NUMBER_OF_DAYS = 14               # 2 weeks
ENGINEERS_PER_TEAM_PER_SHIFT = 3
EMAIL_DOMAIN = "acmeglobalfoods.example"  # ".example" is reserved: it can never be a real address

TEAMS = [
    "Azure", "AWS", "GCP", "Storage & Backup", "Windows", "Linux", "Database",
    "Citrix", "Microsoft 365", "DevSecOps", "Application Development", "Network",
]

# (shift name, start time IST, end time IST). Night ends the next morning.
SHIFTS = [
    ("Morning", "06:00", "14:00"),
    ("Afternoon", "14:00", "22:00"),
    ("Night", "22:00", "06:00"),
]

# Made-up names. 37 first names x 30 last names: because 37 and 30 share no
# common factor, pairing them in order gives 1,110 unique combinations.
FIRST_NAMES = [
    "Aarav", "Bianca", "Chen", "Divya", "Emeka", "Fatima", "Gustavo", "Hana",
    "Ishaan", "Julia", "Kenji", "Lerato", "Mateo", "Nadia", "Oluwaseun", "Pooja",
    "Quentin", "Rania", "Sanjay", "Tamara", "Umar", "Valentina", "Wei", "Ximena",
    "Yusuf", "Zara", "Arjun", "Bettina", "Carlos", "Deepa", "Elif", "Farhan",
    "Grace", "Hiroshi", "Ines", "Joel", "Kavya",
]
LAST_NAMES = [
    "Acharya", "Banerjee", "Castillo", "Dlamini", "Eriksen", "Fernandes", "Gupta",
    "Hoffmann", "Ibrahim", "Jansen", "Kowalski", "Lindqvist", "Moreau", "Nakamura",
    "Okafor", "Pillai", "Quispe", "Rossi", "Sato", "Tanaka", "Usman", "Varga",
    "Wagner", "Xu", "Yilmaz", "Zhou", "Menon", "Kaur", "Novak", "Reddy",
]


def make_person(number):
    """Turn a person number (0, 1, 2, ...) into an ID, a name and an email."""
    first = FIRST_NAMES[number % len(FIRST_NAMES)]
    last = LAST_NAMES[number % len(LAST_NAMES)]
    person_id = f"E{number + 1:03d}"                        # E001, E002, ...
    email = f"{first.lower()}.{last.lower()}@{EMAIL_DOMAIN}"
    return person_id, f"{first} {last}", email


def build_people():
    """
    Decide who works where. Each person keeps the same team and shift for the
    whole 2 weeks (simple on purpose; real rosters rotate).
    Returns a dict: (team or role, shift name) -> list of people.
    """
    people = {}
    number = 0
    for team in TEAMS:
        for shift_name, _, _ in SHIFTS:
            people[(team, shift_name)] = []
            for _ in range(ENGINEERS_PER_TEAM_PER_SHIFT):
                people[(team, shift_name)].append(make_person(number))
                number += 1
    # One desk-wide team lead and one human dispatcher per shift.
    for role in ["Shift Team Lead", "Dispatcher"]:
        for shift_name, _, _ in SHIFTS:
            people[(role, shift_name)] = [make_person(number)]
            number += 1
    return people


def main():
    people = build_people()

    # Safety check: no two people may share a name.
    all_names = [p[1] for group in people.values() for p in group]
    assert len(all_names) == len(set(all_names)), "Duplicate name found!"

    rows = []
    for day_offset in range(NUMBER_OF_DAYS):
        day = START_DATE + timedelta(days=day_offset)
        for shift_name, start, end in SHIFTS:
            # Engineers, team by team
            for team in TEAMS:
                for person_id, name, email in people[(team, shift_name)]:
                    rows.append([day.isoformat(), day.strftime("%a"), shift_name, start, end,
                                 team, person_id, name, "Engineer", email])
            # Desk-wide roles (they cover all teams)
            for role in ["Shift Team Lead", "Dispatcher"]:
                person_id, name, email = people[(role, shift_name)][0]
                rows.append([day.isoformat(), day.strftime("%a"), shift_name, start, end,
                             "All teams", person_id, name, role, email])

    output_file = Path(__file__).parent / "roster.csv"
    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "day", "shift", "shift_start_ist", "shift_end_ist",
                         "team", "person_id", "name", "role", "email"])
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows for {len(all_names)} people to {output_file}")


if __name__ == "__main__":
    main()
