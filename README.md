# Job Market Data Model
 
A pipeline that collects job adverts from public APIs into MySQL and models them as a star schema for analysis.
 
**Question:** Which data and business roles are open to applicants in Nigeria and elsewhere, at what seniority, and with what stated pay?
 
## How it works
 
1. `load_real_jobs.py` searches 16 job titles and loads adverts into `raw_job_posts`. Re-running it does not duplicate adverts.
2. `model.sql` cleans the raw data in a staging view (`stg_jobs`) and builds the star schema.
 
Himalayas needs no key. Adzuna and Jooble are skipped unless you add your own keys.
 
## Schema
 
![Star schema](schema.png)
 
`fact_job_posting` holds one row per advert, linked to date, company, country, role, job type and pay basis.
 
## Run it
 
Requires Python 3 and MySQL 8.0.21 or later.
 
```bash
pip install -r requirements.txt
mysql -u root -p -e "CREATE DATABASE job_match"
python load_real_jobs.py
mysql -u root -p -e "source model.sql"
```
 
## Known limitations
 
- An advert found under several countries or titles keeps only the first, which biases country and role counts.
- The staging view reads Himalayas field names, so Adzuna and Jooble adverts lose date, job type and pay period.
- Salaries are in different currencies and pay periods, and many adverts may not state one.
- Results are a snapshot of adverts from these sources, not the whole job market.
 
## Next steps
 
Add a bridge table for country and search title, map each source's fields, and build a dashboard.
 
## Author
 
**Abdulganiyu Sodeeq Adebayo (Bayo)**, Bayo Analytics
 
