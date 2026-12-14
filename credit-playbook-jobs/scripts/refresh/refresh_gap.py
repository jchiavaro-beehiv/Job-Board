"""Use gap.how's public index to find jobs and verify them against employer feeds."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from subprocess import TimeoutExpired
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo
import json
import re

from refresh import OUTPUT_DIR, EXCLUDED_TITLE, FEEDS, ROOT, TOPIC, download, key, lines, normalize, summary

INDEX_URL = "https://gap.how/fintechjobs/jobs.json"
PROVIDERS = {"greenhouse": "g", "ashby": "a", "lever": "l", "smartrecruiters": "s"}
GREENHOUSE_EU = "https://boards-api.eu.greenhouse.io/v1/boards/{}/jobs?content=true"
SMART_DETAIL = "https://api.smartrecruiters.com/v1/companies/{}/postings/{}"
SECTORS = {
    "baas": "Banking & cards", "infra": "Fintech infrastructure", "payments": "Payments",
    "neobank": "Banking & cards", "spend": "Fintech infrastructure", "stablecoin": "Digital assets",
    "crypto": "Digital assets", "crossborder": "Payments", "lending": "Consumer lending",
    "wealth": "Capital markets & investing", "rwa": "Digital assets", "payroll": "Fintech infrastructure",
}

def listing_id(url, provider):
    parsed = urlsplit(url)
    if provider == "g":
        job_id = parse_qs(parsed.query).get("gh_jid", [""])[0]
        if job_id.isdigit():
            return job_id
        match = re.search(r"/jobs/(\d+)/?$", parsed.path)
    elif provider == "s":
        match = re.fullmatch(r"/[^/]+/(\d+)(?:-[^/]+)?/?", parsed.path)
    else:
        match = re.search(r"/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(?:/apply)?/?$", parsed.path, re.I)
    return match[1].lower() if match else ""

def read_feed(url):
    try:
        raw = download(url, 14)
        return json.loads(raw) if raw else None
    except (ValueError, TimeoutExpired):
        return None

def smart_job(post, company):
    location = post.get("location") or {}
    title = (post.get("name") or "").strip()
    url = post.get("postingUrl")
    if (not post.get("active") or post.get("visibility") != "PUBLIC" or not title or
            EXCLUDED_TITLE.search(title) or location.get("country", "").lower() != "us" or
            not url or urlsplit(url).scheme != "https"):
        return None
    sections = (post.get("jobAd") or {}).get("sections") or {}
    body = lines((sections.get("jobDescription") or {}).get("text"))
    dept = (post.get("function") or {}).get("label") or ""
    compensation = post.get("compensation") or {}
    low, high = compensation.get("min"), compensation.get("max")
    period = compensation.get("period")
    pay = ""
    if (compensation.get("currency") == "USD" and period in {"YEARLY", "HOURLY"} and
            isinstance(low, (float, int)) and isinstance(high, (float, int)) and 0 < low <= high):
        suffix = "/hour" if period == "HOURLY" else ""
        pay = f"${low:,.0f}{suffix}" if low == high else f"${low:,.0f}–${high:,.0f}{suffix}"
    place = ", ".join(filter(None, (location.get("city"), location.get("region"), "United States")))
    return {
        "company": company["name"], "type": company["type"], "title": title, "location": place,
        "mode": "Hybrid" if location.get("hybrid") else ("Remote" if location.get("remote") else ""),
        "department": dept, "url": url, "posted": (post.get("releasedDate") or "")[:10],
        "pay": pay, "description": summary(body), "focus": bool(TOPIC.search(title + " " + dept)),
    }

def company_jobs(company, provider, token, listings):
    # Require the same posting ID in the discovery index and in the employer feed.
    candidates = {job_id for row in listings if (job_id := listing_id(row["u"], provider))}
    if not candidates:
        return []
    if provider == "s":
        with ThreadPoolExecutor(max_workers=5) as pool:
            details = pool.map(read_feed, (SMART_DETAIL.format(token, job_id) for job_id in candidates))
            return [job for item in details if item and (job := smart_job(item, company))]

    is_eu_board = provider == "g" and any(urlsplit(item["u"]).hostname == "job-boards.eu.greenhouse.io"
                                         for item in listings)
    endpoint = GREENHOUSE_EU if is_eu_board else FEEDS[provider]
    payload = read_feed(endpoint.format(token))
    if payload is None:
        return []
    rows = payload if isinstance(payload, list) else payload.get("jobs", [])
    jobs = []
    for post in rows:
        if provider == "l":
            post_id = post.get("id") or listing_id(post.get("hostedUrl") or "", provider)
        else:
            post_id = str(post.get("id") or "")
        if post_id.lower() in candidates and (job := normalize(post, company, provider)):
            jobs.append(job)
    return jobs

def employer_details(row, known_by_name, known_by_domain):
    name = row.get("name") or ""
    domain = (row.get("domain") or "").lower().removeprefix("www.")
    name, kind = known_by_name.get(key(name)) or known_by_domain.get(domain) or (
        name, SECTORS.get(row.get("sector"), "Fintech"))
    return {"name": name, "type": kind}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, help="Reuse a downloaded copy of the public index")
    args = parser.parse_args()
    index = json.loads(args.index.read_text()) if args.index else read_feed(INDEX_URL)
    if not isinstance(index, dict):
        raise SystemExit("Gap index unavailable. Existing output preserved.")

    listings = defaultdict(list)
    for job in index.get("jobs", []):
        if "US" in job.get("r", []) and not EXCLUDED_TITLE.search(job.get("t", "")):
            listings[job["c"]].append(job)

    directory = [line.split("|") for line in (ROOT / "companies.tsv").read_text().splitlines() if line]
    names = {key(name): (name, kind) for name, kind, _, _ in directory}
    domains = {domain.lower().removeprefix("www."): (name, kind) for name, kind, _, domain in directory if domain}
    queries = []
    for row in index.get("companies", []):
        provider_name, _, token = (row.get("ats") or "").partition(":")
        provider = PROVIDERS.get(provider_name)
        company = employer_details(row, names, domains)
        if provider and company["name"] and re.fullmatch(r"[a-zA-Z0-9_-]+", token) and listings[row["id"]]:
            queries.append((company, provider, token, listings[row["id"]]))

    with ThreadPoolExecutor(max_workers=20) as pool:
        collected = pool.map(lambda query: company_jobs(*query), queries)
        by_url = {row["url"]: row for jobs in collected for row in jobs}
    if not by_url:
        raise SystemExit("No employer listings verified. Existing output preserved.")

    employers = {row["company"] for row in by_url.values()}
    output = OUTPUT_DIR / "gap-jobs.json"
    tmp = output.with_suffix(".tmp")
    data = {"checkedAt": datetime.now(ZoneInfo("America/New_York")).date().isoformat(),
            "jobs": sorted(by_url.values(), key=lambda row: (row["company"], row["title"], row["url"]))}
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(output)
    print(f"Found {len(index['jobs'])} index records and {sum(map(len, listings.values()))} U.S. candidates. "
          f"Verified {len(by_url)} roles across {len(employers)} employers.")

if __name__ == "__main__":
    main()
