"""Build the board from public employer career pages and ATS feeds.

Optional --accounts and --vault files are local source inputs outside this repository.
The output contains only fields from public postings and aggregate coverage.
"""

import argparse
import concurrent.futures
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT.parent.parent / "public"
FEEDS = {
    "g": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "a": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
    "l": "https://api.lever.co/v0/postings/{}?mode=json",
}
SITE_LINK = re.compile(r'(?:boards(?:-api)?\.greenhouse\.io|job-boards\.greenhouse\.io|jobs\.ashbyhq\.com|jobs\.lever\.co)/([\w-]+)', re.I)
USA = re.compile(r'\b(?:united states|u\.?s\.?a?\b|remote[- ,(]+us\b|nyc|new york|san francisco|bay area|silicon valley|austin|chicago|seattle|boston|denver|atlanta|miami|dallas|phoenix|charlotte|detroit|los angeles|san diego|salt lake city|philadelphia|washington d\.c\.|washington, dc|jersey city|palo alto|houston|baltimore|portland, or|columbus|wilmington|oakland|tampa|minneapolis|sacramento|kansas city|milwaukee|madison|nashville|irvine|raleigh|sandy|birmingham, al|lehi|san jose|schaumburg|arlington, va|newark, de|redwood city|san mateo|menlo park|richmond|connecticut|california|colorado|utah|vermont|nevada|indiana|maryland|massachusetts|new jersey|florida|delaware|michigan|north carolina|georgia|arizona|texas|illinois|virginia|oregon|wisconsin|ohio|pennsylvania)\b|(?:,\s*|\()(?-i:AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)(?=\b)', re.I)
TOPIC = re.compile(r'capital markets?|securiti[sz]|structured (?:finance|credit)|treasury|warehouse lend|loan trading|asset[- ]backed|fixed income|funding|credit|underwrit|lending|loan|collections|portfolio|origination', re.I)
SALARY = re.compile(r'(?:(?:US)?\$\s?)(\d[\d,.]*\s?[kK]?)\s*(?:to|[–—-])\s*(?:(?:US)?\$\s?)?(\d[\d,.]*\s?[kK]?)')
BLOCKS = {'p', 'li', 'br', 'div', 'h1', 'h2', 'h3', 'h4', 'section'}
EXCLUDED_TITLE = re.compile(r"\bCLOs?\b", re.I)
KEY_NAME = re.compile(r'[^a-z0-9]+')

def key(value):
    return KEY_NAME.sub('', re.sub(r'\b(?:incorporated|corporation|inc|llc|ltd)\.?$', '', value.lower().strip()))

def download(url, seconds=10):
    proc = subprocess.run(["curl", "-fsSL", "--max-time", str(seconds), "--max-filesize",
                           "18000000", "--proto", "=https", "--proto-redir", "=https", url],
                          capture_output=True, timeout=seconds + 2)
    return proc.stdout.decode("utf-8", errors="replace") if not proc.returncode else ""

class JobText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.chunks = []
    def handle_starttag(self, tag, attrs):
        if tag in BLOCKS:
            self.chunks.append("\n")
    def handle_endtag(self, tag):
        if tag in BLOCKS:
            self.chunks.append("\n")
    def handle_data(self, data):
        self.chunks.append(data)

def lines(value):
    parser = JobText()
    parser.feed(unescape(value or ""))
    return [s for line in ''.join(parser.chunks).splitlines() if (s := ' '.join(line.split()))]

def pay_number(raw):
    val = raw.strip().lower().replace(',', '')
    return round(float(val.rstrip('k')) * (1000 if val.endswith('k') else 1), 2)

def role_pay(post, body, provider):
    if provider == "a":
        comp = post.get("compensation") or {}
        if comp.get("compensationTierSummary"):
            return comp["compensationTierSummary"]
    matches = []
    anchor = re.compile(r'base (?:pay|salary|compensation)|salary range|pay range|compensation range|annual salary|\bsalary\b|estimated compensation|\bcompensation\b', re.I)
    for i, line in enumerate(body):
        if not anchor.search(line):
            continue
        context = ' '.join(body[i:i+3])
        if re.search(r'CAD|AUD|NZD|HKD|SGD', line, re.I):
            continue
        for match in SALARY.finditer(context):
            try:
                minimum, maximum = map(pay_number, match.groups())
            except ValueError:
                continue
            if 12 <= minimum <= maximum <= 2000000 and (maximum < 500 or minimum >= 1000):
                unit = "/hour" if maximum < 500 else ""
                display = f"${minimum:,.0f}–${maximum:,.0f}{unit}"
                if display not in matches:
                    matches.append(display)
        if not matches:
            single = re.search(r'\$\s?(\d[\d,.]*)\s*(?:per hour|/hr|hourly|annually|per year)', context, re.I)
            if single:
                amount = pay_number(single[1])
                suffix = "/hour" if amount < 500 else ""
                matches.append(f"${amount:,.0f}{suffix}")
    return " · ".join(matches[:4])

def summary(body):
    heading = re.compile(r'^(?:what you.ll do|your (?:role|responsibilities)|responsibilities|about the (?:role|job)|in this role|the role|role overview|what you will do|job overview)', re.I)
    start = next((i + 1 for i, line in enumerate(body) if heading.match(line) and len(line) < 65), 0)
    choices = [x for x in body[start:start+10] if len(x.split()) >= 8]
    if not choices:
        choices = [x for x in body if len(x.split()) >= 10]
    excerpt = ' '.join(choices[:1]).split()
    return ' '.join(excerpt[:25]) + ('…' if len(excerpt) > 25 else '')

def normalize(post, company, provider):
    if provider == "a":
        if post.get("isListed") is False:
            return
        location = "; ".join(dict.fromkeys(filter(None, [post.get("location"), *[
            x.get("location") for x in (post.get("secondaryLocations") or []) if isinstance(x, dict)
        ]])))
        url = post.get("jobUrl")
        dept = post.get("department") or ""
        body = lines(post.get("descriptionHtml") or post.get("descriptionPlain"))
        date = post.get("publishedAt")
        mode = post.get("workplaceType") or ""
    elif provider == "g":
        location = (post.get("location") or {}).get("name", "")
        url = post.get("absolute_url")
        dept = ", ".join(d.get("name", "") for d in (post.get("departments") or []))
        body = lines(post.get("content"))
        date = post.get("first_published")
        mode = ""
    else:
        categories = post.get("categories") or {}
        location = categories.get("location", "")
        url = post.get("hostedUrl")
        dept = categories.get("team") or ""
        body = lines(post.get("descriptionPlain") or post.get("description"))
        body.extend(line for section in post.get("lists", []) for line in lines(section.get("content")))
        body.extend(lines(post.get("additionalPlain") or post.get("additional")))
        date = None
        mode = post.get("workplaceType") or ""
    location = location or ""
    title = (post.get("title") or post.get("text") or "").strip()
    if company["name"] == "Carvana" and not TOPIC.search(title + " " + dept):
        return
    if not title or EXCLUDED_TITLE.search(title) or not url or urlparse(url).scheme != "https" or not USA.search(location):
        return
    if mode.lower() not in {"remote", "hybrid", "onsite"}:
        mode = "Hybrid" if "hybrid" in location.lower() else ("Remote" if "remote" in location.lower() else "")
    return {"company": company["name"], "type": company["type"], "title": title, "location": location,
            "mode": mode.capitalize(), "department": dept, "url": url, "posted": (date or "")[:10],
            "pay": role_pay(post, body, provider), "description": summary(body),
            "focus": bool(TOPIC.search(title + ' ' + dept))}

def provider_for(url):
    return "g" if "greenhouse.io/" in url else ("a" if "ashbyhq.com/" in url else "l")

def find_boards(domain):
    parsed = urlparse(domain if "://" in domain else "https://" + domain)
    host = parsed.hostname or ""
    if not re.fullmatch(r'(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}', host):
        return []
    root = f"https://{host}"
    for url in [root + "/careers", root + "/jobs", root]:
        page = download(url, 5)
        if page:
            boards = [(provider_for(m[0]), m[1]) for m in SITE_LINK.finditer(page)]
            boards = [pair for pair in boards if pair[1].lower() not in {"embed", "v1", "job_board"}]
            if boards:
                return list(dict.fromkeys(boards))[:4]
    return []

def collect(company):
    status = "No supported feed found"
    boards = company["boards"]
    if not boards and company["domain"]:
        boards = find_boards(company["domain"])
    for provider, token in boards:
        try:
            raw = download(FEEDS[provider].format(token))
            if not raw:
                continue
            payload = json.loads(raw)
            posts = payload if provider == "l" else payload.get("jobs", [])
            if not isinstance(posts, list):
                continue
            rows = [row for post in posts if (row := normalize(post, company, provider))]
            company["boards"] = [(provider, token)]
            return rows, "Feed checked"
        except (ValueError, TypeError, AttributeError, subprocess.TimeoutExpired):
            status = "Feed unavailable"
    return [], status

def compile_companies(args):
    companies = {}
    supplemental = set()
    def add(name, kind="Fintech", boards=None, domain=""):
        item = companies.setdefault(key(name), {"name": name, "type": kind, "boards": [], "domain": domain})
        if not item["domain"]:
            item["domain"] = domain
        if boards:
            item["boards"] = boards
        return item

    for line in (ROOT / "companies.tsv").read_text().splitlines():
        name, kind, boards, domain = line.split("|")
        add(name, kind, [tuple(b.split(":")) for b in boards.split(",") if b], domain)
    if args.forbes:
        blob = args.forbes.read_text()
        data = json.loads(re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', blob, re.S)[1])
        def scan(value):
            if isinstance(value, dict):
                if str(value.get("naturalId", "")).startswith("fred/company/") and value.get("name"):
                    add(value["name"], domain=value.get("webSite") or "")
                    supplemental.add(key(value["name"]))
                for field in value.values():
                    scan(field)
            elif isinstance(value, list):
                for field in value:
                    scan(field)
        scan(data)
    if args.vault:
        vault = json.loads(args.vault.read_text())
        for name in vault:
            add(name)
            supplemental.add(key(name))
    for name in (ROOT / "cbi-candidates.txt").read_text().strip().split("|"):
        add(name)
        supplemental.add(key(name))
    matched_crm = 0
    if args.accounts:
        for row in json.loads(args.accounts.read_text()):
            name, site = row["name"], row["url"]
            if site or key(name) in companies:
                add(name, domain=site or "")
                matched_crm += 1

    # Employers from a source list without confirmed domains remain candidates.
    return companies, supplemental, matched_crm

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--accounts", type=Path)
    parser.add_argument("--forbes", type=Path)
    parser.add_argument("--vault", type=Path)
    parser.add_argument("--date", help="Override the verification date (YYYY-MM-DD)")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR / "jobs.json")
    args = parser.parse_args()
    companies, supplemental, matched_crm = compile_companies(args)
    candidates = [c for c in companies.values() if c["domain"] or c["boards"]]
    if not args.accounts and args.output.exists():
        print("Refreshing the saved public feed roster.")
        roster = ROOT / "public-feed-roster.json"
        for entry in json.loads(roster.read_text()) if roster.exists() else []:
            if key(entry["name"]) not in companies:
                companies[key(entry["name"])] = entry
                candidates.append(entry)
    rows = {}
    checked = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as pool:
        futures = {pool.submit(collect, company): company for company in candidates}
        for future in concurrent.futures.as_completed(futures):
            company = futures[future]
            try:
                postings, status = future.result()
            except subprocess.TimeoutExpired:
                postings, status = [], "Feed unavailable"
            if status == "Feed checked":
                checked.append(company)
            for posting in postings:
                rows.setdefault(posting["url"], posting)
    if not rows:
        raise SystemExit("No jobs retrieved. Existing output preserved.")
    deduped = {}
    for row in sorted(rows.values(), key=lambda row: (-len(row["location"]), row["url"])):
        signature = (row["company"], row["title"], row["department"], row["description"], row["pay"])
        if row["description"] and signature in deduped:
            representative = deduped[signature]
            locations = list(dict.fromkeys((representative["location"] + "; " + row["location"]).split("; ")))
            representative["location"] = "; ".join(locations)
            continue
        deduped[signature if row["description"] else (row["url"],)] = row
    jobs = sorted(deduped.values(), key=lambda row: (row["company"].lower(), row["title"].lower()))
    public_roster = [dict(c, domain="") for c in checked if c["boards"]]
    (ROOT / "public-feed-roster.json").write_text(json.dumps(public_roster, ensure_ascii=False, indent=2) + "\n")
    payload = {"checkedAt": args.date or datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d"),
               "jobs": jobs, "checkedCompanies": len(checked)}
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
    tmp.replace(args.output)
    print(f"{len(jobs)} U.S. roles across {len({j['company'] for j in jobs})} employers, "
          f"{sum(bool(j['pay']) for j in jobs)} with employer-listed pay.")
    print(f"{len(candidates)} employer boards attempted, {len(checked)} feeds checked. "
          f"{len(supplemental)} distinct list candidates and {matched_crm} matched Salesforce records.")

if __name__ == "__main__":
    main()
