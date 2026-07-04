"""
ClimaSync - Comfort Vote Generator (fully online)

Fetches the live employee roster and zone status from the deployed Apps
Script backend, generates realistic historical comfort votes (temperature-
paired, two per working day, 20 weeks), and bulk-uploads them straight into
the ComfortVotes tab. No local CSV output - this only talks to the Sheet.

The per-employee "ideal_temp_c" ground truth used to generate believable
votes is intentionally kept as a private constant in this script, not in
the live Employees sheet - it's the answer key the comfort model is meant
to discover from votes, not something it should be handed directly.

The Apps Script URL is read, in order of preference:
  1. the CLIMASYNC_APPS_SCRIPT_URL environment variable
  2. apps_script_url from .streamlit/secrets.toml

Usage:
    python mock_data_generator.py
"""

import os
import random
import re
from datetime import date, timedelta

import requests

random.seed(42)  # reproducible demo data

WEEKS = 20
DAYS_PER_WEEK = 5
START_DATE = date(2026, 1, 5)  # a Monday
MORNING_WINDOW = (8 * 60, 12 * 60)
AFTERNOON_WINDOW = (13 * 60, 17 * 60)
VOTE_SLOPE_PER_DEGREE = 0.9
LOCATION_LABEL = "LTTS Vadodara"
UPLOAD_CHUNK_SIZE = 500  # rows per bulk request, keeps each call small and fast

FEEDBACK_MAP = {
    1: {"emoji": "🥶", "label": "Chill"},
    2: {"emoji": "😌", "label": "Cool"},
    3: {"emoji": "🙂", "label": "Comfortable"},
    4: {"emoji": "😓", "label": "Warm"},
    5: {"emoji": "🥵", "label": "Too Hot"},
}

OUTDOOR_CONDITIONS_WARM = ["Clear sky", "Mainly clear", "Partly cloudy"]
OUTDOOR_CONDITIONS_MILD = ["Partly cloudy", "Overcast"]

# Private ground truth: each employee's true comfort temperature, used only
# to generate realistic synthetic votes. Not exposed in the live Employees
# sheet - the comfort model has to recover this from vote history alone.
EMPLOYEE_IDEAL_TEMP_C = {
    "EMP1001": 25.5, "EMP1002": 24.5, "EMP1003": 24.5, "EMP1004": 25.5, "EMP1005": 24.5,
    "EMP1006": 22.5, "EMP1007": 21.5, "EMP1008": 22.5, "EMP1009": 21.5, "EMP1010": 22.5,
    "EMP1011": 25.5, "EMP1012": 23.5, "EMP1013": 21.5, "EMP1014": 24.5, "EMP1015": 22.5,
    "EMP1016": 23.5, "EMP1017": 23.5, "EMP1018": 24.5, "EMP1019": 23.5, "EMP1020": 22.5,
}


def get_apps_script_url():
    env_url = os.environ.get("CLIMASYNC_APPS_SCRIPT_URL")
    if env_url:
        return env_url

    secrets_path = os.path.join(".streamlit", "secrets.toml")
    if os.path.exists(secrets_path):
        with open(secrets_path, encoding="utf-8") as f:
            content = f.read()
        match = re.search(r'apps_script_url\s*=\s*"([^"]+)"', content)
        if match:
            return match.group(1)

    raise RuntimeError(
        "No Apps Script URL found. Set the CLIMASYNC_APPS_SCRIPT_URL environment "
        "variable, or add apps_script_url to .streamlit/secrets.toml."
    )


def fetch_sheet(url, sheet_name):
    response = requests.get(url, params={"sheet": sheet_name}, timeout=20)
    response.raise_for_status()
    data = response.json()
    if isinstance(data, dict) and "error" in data:
        raise RuntimeError(f"Error fetching {sheet_name}: {data['error']}")
    return data


def working_days(start, weeks, days_per_week):
    current = start
    produced = 0
    while produced < weeks * days_per_week:
        if current.weekday() < days_per_week:
            yield current
            produced += 1
        current += timedelta(days=1)


def minute_to_hhmm(minute_of_day):
    h, m = divmod(int(minute_of_day), 60)
    return f"{h:02d}:{m:02d}:00"


def simulate_zone_temp(base_temp_c, minute_of_day):
    peak_minute = 13 * 60 + 30
    hours_from_peak = abs(minute_of_day - peak_minute) / 60.0
    midday_bump = 1.2 * max(0.0, 1 - hours_from_peak / 4.0)
    morning_dip = -0.4 if minute_of_day < 10 * 60 else 0.0
    noise = random.gauss(0, 0.3)
    return round(base_temp_c + midday_bump + morning_dip + noise, 1)


def simulate_outdoor(minute_of_day):
    peak_minute = 15 * 60
    hours_from_peak = abs(minute_of_day - peak_minute) / 60.0
    midday_bump = 6.0 * max(0.0, 1 - hours_from_peak / 6.0)
    base_outdoor = 27.0
    temp = round(base_outdoor + midday_bump + random.gauss(0, 0.8), 1)
    apparent = round(temp + random.uniform(0.5, 2.0), 1)
    condition = random.choice(OUTDOOR_CONDITIONS_WARM if temp > 29 else OUTDOOR_CONDITIONS_MILD)
    return temp, apparent, condition


def vote_from_temp(ideal_temp_c, actual_temp_c):
    diff = actual_temp_c - ideal_temp_c
    raw = 3 + diff * VOTE_SLOPE_PER_DEGREE + random.gauss(0, 0.35)
    return max(1, min(5, round(raw)))


def random_minute_in(window):
    return random.randint(*window)


def build_vote_rows(employees, zone_baseline_temp):
    dates = list(working_days(START_DATE, WEEKS, DAYS_PER_WEEK))
    rows = []

    for emp in employees:
        emp_id = emp["employee_id"]
        ideal_temp = EMPLOYEE_IDEAL_TEMP_C.get(emp_id)
        if ideal_temp is None:
            print(f"  skipping {emp_id} - no ground-truth preference configured "
                  f"(new employee not in EMPLOYEE_IDEAL_TEMP_C)")
            continue

        zone_id = emp["zone_id"]
        base_temp = zone_baseline_temp.get(zone_id, 23.5)

        for d in dates:
            for window in (MORNING_WINDOW, AFTERNOON_WINDOW):
                minute = random_minute_in(window)
                zone_temp = simulate_zone_temp(base_temp, minute)
                outdoor_temp, outdoor_apparent, outdoor_condition = simulate_outdoor(minute)
                vote = vote_from_temp(ideal_temp, zone_temp)
                feedback = FEEDBACK_MAP[vote]

                submitted_iso = f"{d.isoformat()}T{minute_to_hhmm(minute)}"
                rows.append({
                    "employeeId": emp_id,
                    "employeeName": emp["name"],
                    "zoneId": zone_id,
                    "zoneTempC": zone_temp,
                    "outdoorTempC": outdoor_temp,
                    "outdoorApparentTempC": outdoor_apparent,
                    "outdoorWeatherCondition": outdoor_condition,
                    "tempFeedbackValue": vote,
                    "tempFeedbackLabel": feedback["label"],
                    "emoji": feedback["emoji"],
                    "submittedAtISO": submitted_iso,
                    "submittedAtLocal": submitted_iso.replace("T", " "),
                    "location": LOCATION_LABEL,
                })

    rows.sort(key=lambda r: r["submittedAtISO"])
    return rows


def upload_rows(url, rows):
    total_inserted = 0
    for i in range(0, len(rows), UPLOAD_CHUNK_SIZE):
        chunk = rows[i:i + UPLOAD_CHUNK_SIZE]
        response = requests.post(
            url, json={"action": "bulk_append_votes", "rows": chunk}, timeout=60
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("success"):
            raise RuntimeError(f"Upload failed: {result.get('error')}")
        total_inserted += result.get("inserted", 0)
        print(f"  uploaded rows {i + 1}-{i + len(chunk)} "
              f"({result.get('inserted')} inserted)")
    return total_inserted


def main():
    url = get_apps_script_url()

    print("Fetching live employee roster...")
    employees = fetch_sheet(url, "Employees")
    print(f"  found {len(employees)} employees")

    print("Fetching live zone status (used as temperature baseline)...")
    zone_status = fetch_sheet(url, "ZoneStatus")
    zone_baseline_temp = {
        z["zone_id"]: float(z["current_temp_c"])
        for z in zone_status if z.get("current_temp_c") not in (None, "")
    }

    print("Generating synthetic vote history...")
    rows = build_vote_rows(employees, zone_baseline_temp)
    print(f"  generated {len(rows)} votes")

    print("Uploading to ComfortVotes (bulk)...")
    inserted = upload_rows(url, rows)
    print(f"Done - {inserted} votes now in the live ComfortVotes sheet.")


if __name__ == "__main__":
    main()
