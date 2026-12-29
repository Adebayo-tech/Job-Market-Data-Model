"""Pull real job adverts from three free APIs into MySQL table job_match.raw_job_posts.

Setup (once):  pip install requests mysql-connector-python
Run:           python load_real_jobs.py
Safe to re-run: existing adverts are updated, not duplicated.
Himalayas works without a key. Adzuna and Jooble are skipped until you add keys below.
"""
import hashlib
import json
import time
from getpass import getpass

import mysql.connector
import requests

# Himalayas: remote jobs, filtered by the country applicants can work from
HIMALAYAS_COUNTRIES = ["NG", "GH", "KE", "ZA", "GB", "US"]
HIMALAYAS_PAGES = 3

# Adzuna: free key from https://developer.adzuna.com (no Nigeria)
ADZUNA_APP_ID = ""
ADZUNA_APP_KEY = ""
ADZUNA_COUNTRIES = {"gb": "GBP", "us": "USD", "za": "ZAR", "ca": "CAD"}

# Jooble: one key per country site, e.g. "Nigeria": "your-key" (from ng.jooble.org/api/about)
JOOBLE_KEYS = {}

TITLES = [
    "Data Analyst", "Data Engineer", "BI Developer", "Data Scientist",
    "Accountant", "Financial Analyst", "Sales Executive",
    "Digital Marketing Specialist", "Customer Service Officer",
    "Logistics Coordinator", "Procurement Officer", "Supply Chain Analyst",
    "HR Officer", "Recruiter", "Research Officer", "Project Manager",
]

CREATE = """
CREATE TABLE IF NOT EXISTS raw_job_posts (
    post_id       CHAR(64) PRIMARY KEY,
    source        VARCHAR(20) NOT NULL,
    country       VARCHAR(60) NOT NULL,
    search_title  VARCHAR(150),
    job_title     TEXT,
    company_name  TEXT,
    location      TEXT,
    min_salary    DECIMAL(14,2),
    max_salary    DECIMAL(14,2),
    salary_text   TEXT,
    currency      VARCHAR(10),
    raw_json      JSON NOT NULL,
    loaded_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
)
"""

COLUMNS = ["post_id", "source", "country", "search_title", "job_title", "company_name",
           "location", "min_salary", "max_salary", "salary_text", "currency", "raw_json"]

UPSERT = (
    f"INSERT INTO raw_job_posts ({', '.join(COLUMNS)}) "
    f"VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
    "ON DUPLICATE KEY UPDATE job_title = VALUES(job_title), min_salary = VALUES(min_salary), "
    "max_salary = VALUES(max_salary), salary_text = VALUES(salary_text), raw_json = VALUES(raw_json)"
)


def call(method, url, **kwargs):
    for _ in range(3):
        r = requests.request(method, url, timeout=30, **kwargs)
        if r.status_code != 429:  # 429 = asked to slow down
            r.raise_for_status()
            return r.json()
        time.sleep(60)
    raise RuntimeError("still rate limited, try again later")


def row(source, country, title, key, raw, **fields):
    record = dict.fromkeys(COLUMNS)
    record.update(fields, source=source, country=country, search_title=title,
                  post_id=hashlib.sha256(f"{source}|{key}".encode()).hexdigest(),
                  raw_json=json.dumps(raw))
    return tuple(record[c] for c in COLUMNS)


def himalayas(country, title):
    for page in range(1, HIMALAYAS_PAGES + 1):
        data = call("GET", "https://himalayas.app/jobs/api/search",
                    params={"q": title, "country": country, "page": page})
        jobs = data["jobs"]
        if not jobs:
            return
        for j in jobs:
            yield row("Himalayas", country, title, j["guid"], j,
                      job_title=j.get("title"), company_name=j.get("companyName"),
                      location="Remote", min_salary=j.get("minSalary"),
                      max_salary=j.get("maxSalary"), currency=j.get("currency"))
        time.sleep(2)


def adzuna(country, title):
    data = call("GET", f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
                params={"app_id": ADZUNA_APP_ID, "app_key": ADZUNA_APP_KEY,
                        "what": title, "results_per_page": 50})
    for j in data["results"]:
        yield row("Adzuna", country.upper(), title, j["id"], j,
                  job_title=j.get("title"),
                  company_name=(j.get("company") or {}).get("display_name"),
                  location=(j.get("location") or {}).get("display_name"),
                  min_salary=j.get("salary_min"), max_salary=j.get("salary_max"),
                  currency=ADZUNA_COUNTRIES[country])
    time.sleep(3)


def jooble(country, title):
    data = call("POST", f"https://jooble.org/api/{JOOBLE_KEYS[country]}",
                json={"keywords": title, "location": country})
    for j in data["jobs"]:
        yield row("Jooble", country, title, j.get("id") or j["link"], j,
                  job_title=j.get("title"), company_name=j.get("company"),
                  location=j.get("location"), salary_text=j.get("salary"))
    time.sleep(2)


def main():
    searches = [(himalayas, c) for c in HIMALAYAS_COUNTRIES]
    if ADZUNA_APP_ID and ADZUNA_APP_KEY:
        searches += [(adzuna, c) for c in ADZUNA_COUNTRIES]
    searches += [(jooble, c) for c in JOOBLE_KEYS]

    db = mysql.connector.connect(
        host="localhost", user="root",
        password=getpass("MySQL password: "), database="job_match",
    )
    cur = db.cursor()
    cur.execute(CREATE)

    for source, country in searches:
        count = 0
        try:
            for title in TITLES:
                for record in source(country, title):
                    cur.execute(UPSERT, record)
                    count += 1
                db.commit()
        except (requests.RequestException, RuntimeError, KeyError, ValueError) as error:
            # Show the problem type only: request errors can contain your API key
            print(f"{source.__name__} {country}: stopped ({type(error).__name__})")
        print(f"{source.__name__} {country}: {count} adverts fetched")

    cur.execute("SELECT source, country, COUNT(*) FROM raw_job_posts GROUP BY source, country")
    for line in cur.fetchall():
        print(*line)
    db.close()


if __name__ == "__main__":
    main()
