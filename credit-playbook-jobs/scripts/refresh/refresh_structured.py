"""Refresh the U.S. structured finance listings from public employer job pages."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
import json
import re
from subprocess import TimeoutExpired
from urllib.parse import urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from refresh import OUTPUT_DIR, EXCLUDED_TITLE, FEEDS, ROOT, USA, download, lines, normalize, role_pay, summary

SPECIALTY = re.compile(r'\b(?:asset[- ](?:backed|based) (?:finance|lend\w*|credit|securit\w*)|structured (?:credit|(?:export )?finance|products?)|'
                       r'(?:securiti[sz](?:ation|ed|ing)|securitised)|warehouse lend\w*|'
                       r'(?:commercial |residential )?mortgage[- ]backed|collateralized (?:loan|debt) obligations?|'
                       r'abs|abf|clo[s]?|rmbs|cmbs|mbs|mortgage (?:quant|valuation)|credit risk transfer)\b', re.I)
RELEVANT_TITLE = re.compile(r'\b(?:credit|research|origination|tranch\w*|investment\w*|portfolio|finance|ratings|valuation|'
                            r'pricing|funding|counsel|structur\w*|trading|markets?|analyst)\b', re.I)
INSTITUTIONAL = re.compile(
    r"\b(?:private credit|alternative credit|liquid credit|opportunistic credit|credit capital markets?|"
    r"credit invest\w*|credit research|public credit|direct lending|credit trading|systematic credit|"
    r"distressed credit|leveraged finance|corporate credit|commercial credit risk|counterparty credit|"
    r"real estate credit|fund finance|private debt|specialty underwrit\w*)\b", re.I
)
CREDIT_TITLE = re.compile(r"\b(?:credit (?:analyst|strategist|risk|research)|(?:quant|trader)[^,]* credit|fixed income research)\b", re.I)
CREDIT_FIRM_TYPES = {"Asset Managers", "Alternative Asset Managers", "Hedge Funds", "Insurance & Reinsurance"}
CORE_FOCUS = re.compile(r'\b(?:technology lead|engineering manager|software engineer|product support)\b', re.I)
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

class CareerPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.schema = []
        self.properties = {}
        self.link = None
        self.links = []
        self.stack = []
        self.captures = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        name = attrs.get("itemprop")
        if name and "content" in attrs:
            self.properties[name] = attrs["content"]
        if tag == "a":
            self.link = (attrs.get("href", ""), [])
        if tag not in VOID_TAGS:
            self.stack.append(tag)
            if tag == "script" and attrs.get("type") == "application/ld+json":
                self.captures.append(["json", len(self.stack), []])
            elif name in {"title", "description"}:
                self.captures.append([name, len(self.stack), []])
        if tag in {"p", "li", "br", "div", "h2", "h3", "h4"}:
            self.append_text("\n")

    def append_text(self, value):
        for _, _, text in self.captures:
            text.append(value)

    def handle_data(self, value):
        self.append_text(value)
        if self.link is not None:
            self.link[1].append(value)

    def handle_endtag(self, tag):
        if tag == "a" and self.link is not None:
            self.links.append((self.link[0], " ".join("".join(self.link[1]).split())))
            self.link = None
        if tag not in self.stack:
            return
        depth = len(self.stack) - self.stack[::-1].index(tag)
        while self.captures and self.captures[-1][1] >= depth:
            name, _, text = self.captures.pop()
            raw = "".join(text)
            if name == "json":
                try:
                    self.schema.extend(job_schema(json.loads(raw)))
                except (json.JSONDecodeError, TypeError):
                    continue
            elif name == "description":
                self.properties[name] = raw
            else:
                self.properties[name] = " ".join(raw.split())
        del self.stack[depth - 1:]
        if tag in {"p", "li", "div", "h2", "h3", "h4"}:
            self.append_text("\n")

def job_schema(value):
    if isinstance(value, list):
        for child in value:
            yield from job_schema(child)
    elif isinstance(value, dict):
        if "JobPosting" in (value.get("@type") or []):
            yield value
        yield from job_schema(value.get("@graph", []))

def load_page(url):
    try:
        html = download(url, 12)
    except TimeoutExpired:
        return CareerPage()
    page = CareerPage()
    page.feed(html)
    if urlsplit(url).hostname == "higher.gs.com" and not page.schema:
        payload = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
        if payload:
            role = json.loads(payload[1]).get("props", {}).get("pageProps", {}).get("role") or {}
            if role.get("status") == "POSTED" and role.get("applyActive"):
                page.schema.append({
                    "title": role.get("jobTitle"), "description": role.get("descriptionHtml"),
                    "jobLocation": [{"address": {"addressLocality": loc.get("city"),
                                                 "addressRegion": loc.get("state"),
                                                 "addressCountry": loc.get("country")}}
                                    for loc in role.get("locations", [])],
                })
    return page

def clean_url(url):
    parts = urlsplit(url)
    if parts.hostname and parts.hostname.endswith("oraclecloud.com"):
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))

def eligible_title(title, kind):
    return (SPECIALTY.search(title) or INSTITUTIONAL.search(title)
            or (kind in CREDIT_FIRM_TYPES and CREDIT_TITLE.search(title)))


def posting_key(url):
    parts = urlsplit(url)
    req_id = re.search(r"/(\d{7,})/?$", parts.path) if "/job/" in parts.path else None
    return (parts.netloc, req_id[1]) if req_id else clean_url(url)


def search_drafts(source):
    page = load_page(source["url"])
    root = urlsplit(source["url"])
    return [
        dict(source, url=urljoin(source["url"], href))
        for href, title in page.links
        if eligible_title(title, source["type"]) and not CORE_FOCUS.search(title) and not EXCLUDED_TITLE.search(title)
        and any(part in href for part in ("/job/", "/job-detail/", "/job-offer/")) and urlsplit(urljoin(source["url"], href)).netloc == root.netloc
    ]

def posted_date(value):
    for fmt in ("%Y-%m-%d", "%a %b %d %H:%M:%S %Z %Y"):
        try:
            return datetime.strptime(value[:10] if fmt == "%Y-%m-%d" else value, fmt).date().isoformat()
        except ValueError:
            continue
    return ""

def base_salary(value):
    if not isinstance(value, dict) or value.get("currency") != "USD":
        return ""
    amounts = value.get("value")
    if not isinstance(amounts, dict):
        return ""
    low = amounts.get("minValue", amounts.get("value"))
    high = amounts.get("maxValue", low)
    if not isinstance(low, (int, float)) or not isinstance(high, (int, float)) or low <= 0 or high < low:
        return ""
    unit = amounts.get("unitText", "").upper()
    if unit not in {"YEAR", "ANNUAL", "HOUR", "HOURLY"}:
        return ""
    suffix = "/hour" if unit in {"HOUR", "HOURLY"} else ""
    return f"${low:,.0f}{suffix}" if low == high else f"${low:,.0f}–${high:,.0f}{suffix}"

def direct_job(source):
    page = load_page(source["url"])
    info = page.schema[0] if page.schema else page.properties
    title = " ".join(unescape(info.get("title") or "").split())
    description = lines(info.get("description"))
    excerpt = " ".join(description)
    if not title or not description or CORE_FOCUS.search(title) or EXCLUDED_TITLE.search(title):
        return None
    structured = bool(SPECIALTY.search(title) or (
        RELEVANT_TITLE.search(title) and SPECIALTY.search(excerpt[:4400]) and not INSTITUTIONAL.search(title)
    ))
    credit = bool(INSTITUTIONAL.search(title) or (
        CREDIT_TITLE.search(title) and (source["type"] in CREDIT_FIRM_TYPES or INSTITUTIONAL.search(excerpt[:4400]))
    ))
    if not structured and not credit:
        return None
    deadline = posted_date(info.get("validThrough") or "")
    if deadline and deadline < today():
        return None
    locations = info.get("jobLocation", []) if page.schema else [{"address": info}]
    if isinstance(locations, dict):
        locations = [locations]
    usa_locations = []
    for place in locations:
        address = place.get("address", {})
        if not isinstance(address, dict):
            continue
        country = address.get("addressCountry", "")
        if isinstance(country, dict):
            country = country.get("name", "")
        label = ", ".join(filter(None, (address.get("addressLocality"), address.get("addressRegion"))))
        if country in {"US", "USA", "United States", "United States of America"}:
            usa_locations.append(label or "United States")
        elif not country and label and USA.search(label):
            usa_locations.append(label)
    if not usa_locations:
        return None
    location = "; ".join(dict.fromkeys(usa_locations))
    return {
        "company": source["name"], "type": source["type"], "title": title, "location": location,
        "mode": "", "department": "", "url": source["url"], "posted": posted_date(info.get("datePosted") or ""),
        "pay": base_salary(info.get("baseSalary")) or role_pay({}, description, "g"),
        "description": summary(description), "focus": True, "structured": structured,
        "institutionalCredit": not structured and credit,
    }

def greenhouse_jobs(source):
    try:
        raw = download(FEEDS["g"].format(source["board"]), 14)
        postings = json.loads(raw).get("jobs", []) if raw else []
    except (TimeoutExpired, ValueError):
        return []
    jobs = []
    for post in postings:
        title = post.get("title", "")
        if CORE_FOCUS.search(title):
            continue
        job = normalize(post, source, "g")
        if not job:
            continue
        structured = bool(SPECIALTY.search(title) or SPECIALTY.search(job["department"]))
        if not structured and re.search(r"\bcapital markets?\b", title, re.I):
            structured = bool(SPECIALTY.search(" ".join(lines(post.get("content")))[:5000]))
        if structured or eligible_title(title, source["type"]):
            jobs.append(dict(job, focus=True, structured=structured, institutionalCredit=not structured))
    return jobs


def today():
    return datetime.now(ZoneInfo("America/New_York")).date().isoformat()

def main():
    source = json.loads((ROOT / "structured-sources.json").read_text())
    with ThreadPoolExecutor(max_workers=16) as pool:
        discovered = pool.map(search_drafts, source["search"])
        raw_pages = source["direct"] + [job for page in discovered for job in page]
        unique_pages = {posting_key(job["url"]): job for job in raw_pages}
        feed_jobs = pool.map(greenhouse_jobs, source["greenhouse"])
        career_jobs = pool.map(direct_job, unique_pages.values())
        jobs = [job for job in career_jobs if job]
        jobs.extend(job for board in feed_jobs for job in board)

    if not jobs:
        raise SystemExit("No institutional listings verified. Existing output preserved.")
    current_links = {posting_key(job["url"]) for job in jobs}
    jobs.extend(job for job in source.get("verified", [])
                if job["recheckBy"] >= today() and not EXCLUDED_TITLE.search(job["title"])
                and posting_key(job["url"]) not in current_links)
    unique_jobs = {posting_key(job["url"]): job for job in jobs}
    final = sorted(unique_jobs.values(), key=lambda job: (job["company"], job["title"], job["location"]))
    output = OUTPUT_DIR / "structured-jobs.json"
    temp = output.with_suffix(".tmp")
    temp.write_text(json.dumps({"checkedAt": today(), "jobs": final}, ensure_ascii=False, separators=(",", ":")))
    temp.replace(output)
    print(f"{len(final)} listings across {len({job['company'] for job in final})} employers: "
          f"{sum(bool(job['structured']) for job in final)} structured finance and "
          f"{sum(bool(job.get('institutionalCredit')) for job in final)} institutional credit")
    for job in final:
        print(f"{job['company']} | {job['title']} | {job['location']} | {job['pay']} | {job['url']}")

if __name__ == "__main__":
    main()
