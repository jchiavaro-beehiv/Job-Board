"use strict";

const titleCategories = [
  ["Operations & Strategy", /\bchief of staff\b/],
  ["General Management", /\b(?:general manager|gm|managing director and ceo|chief executive officer|chief operating officer|country manager|city manager|president & ceo)\b/],
  ["Legal & Compliance", /\b(?:counsel|attorney|paralegal|legal|compliance|aml|bsa|kyc|government affairs|regulatory affairs)\b/],
  ["Security & IT", /\b(?:security|cybersecurity|information technology|it support|it operations|it engineer|systems administrator|identity and access)\b/],
  ["Design & Research", /\b(?:designer|design lead|chief design officer|design manager|design director|design researcher|user research|ux research|design systems)\b/],
  ["Data & Analytics", /\b(?:data (?:scien(?:ce|tist)|analyst|engineer|analytics|architect|platform)|machine learning|ml engineer|ai engineer|business intelligence|analytics engineer|decision scientist|analytics manager|head of analytics|applied ai|research scientist)\b/],
  ["Software Engineering", /\b(?:software|full[ -]?stack|front[ -]?end|back[ -]?end|devops|sre|site reliability|solutions architect|mobile engineer|ios engineer|android engineer|platform engineer|infrastructure engineer|engineering manager|engineering director|director of engineering|vp of engineering|head of engineering|qa engineer|technical lead|chief technology officer|forward deployed engineer|member of technical staff|integration engineering)\b/],
  ["Marketing & Communications", /\b(?:marketing|communications|public relations|editorial|copywriter|brand manager|media buyer|publicist|content strategist|seo|demand generation|creative director|content producer|video editor)\b/],
  ["Product", /\b(?:product (?:manager|owner|lead|management|director|strategy|operations|specialist)|head of product|chief product officer|director of product|technical program manager)\b/],
  ["Sales & Partnerships", /\b(?:sales|account executive|account manager|account director|business development|partnerships|relationship manager|commercial director|sales development|merchant growth|partner growth|partner manager|distribution|go[ -]to[ -]market|gtm)\b/],
  ["People & Talent", /\b(?:recruiter|recruiting|talent|human resources|people (?:partner|operations|experience)|hris|hr business partner|total rewards|learning and development|compensation (?:partner|and benefits|& benefits)|employee relations|people consultant)\b/],
  ["Lending & Servicing", /\bloan funding specialist\b/],
  ["Capital Markets", /\b(?:capital markets?|structured (?:credit|finance|products)|securiti[sz]ation|treasury|asset[- ]backed (?:finance|lending|securities)|funding|liquidity management|warehouse lend(?:ing|er)|loan trad(?:ing|er)|fixed income|balance sheet management|asset liability management)\b/],
  ["Credit Risk", /\b(?:credit (?:risk|analyst|analytics|officer|policy|strategy|decisioning|manager|portfolio|modeling|underwrit)|risk (?:analyst|analytics|modeling|model management|strategy|management|manager)|underwrit(?:er|ing)|chief risk officer|credit quality|consumer credit|merchant risk)\b/],
  ["Fraud & Financial Crime", /\b(?:fraud|financial crime|scam|chargeback|disputes)\b/],
  ["Investing & Portfolio Management", /\b(?:investment|investing|portfolio management|portfolio manager|wealth advisor|financial advisor|trader|trading|research analyst|investor relations|limited partner relations|asset manager|wealth manag(?:er|ement))\b/],
  ["Lending & Servicing", /\b(?:loan|lending|origination|servicing|collections|recovery|mortgage|credit bureau|debt resolution)\b/],
  ["Finance & Accounting", /\b(?:finance|accounting|accountant|controller|fp&a|financial (?:analyst|reporting|planning|operations)|tax|audit|billing|chief financial officer|revenue accounting|accounts payable|accounts receivable)\b/],
  ["Customer Success & Support", /\b(?:customer (?:success|support|care|experience)|client (?:success|service|support)|technical support|implementation|support specialist|customer retention|service delivery|managed services)\b/],
  ["Insurance & Claims", /\b(?:claims?|actuar(?:y|ial)|insurance broker)\b/],
  ["Administration", /\b(?:executive assistant|administrative assistant|office manager|workplace coordinator)\b/],
  ["Operations & Strategy", /\b(?:operations|strategy|strategic initiatives|chief of staff|program manager|project manager|strategic planning|business management|workforce management|business process|procurement|chief administrative officer)\b/],
  ["Data & Analytics", /\b(?:analyst|analytics)\b/],
];

const departmentCategories = [
  ["Capital Markets", /\b(?:capital markets|securiti[sz]ation|treasury|structured finance|funding)\b/],
  ["Credit Risk", /\b(?:credit|underwrit(?:ing|er)|risk)\b/],
  ["Design & Research", /\b(?:design|user research)\b/],
  ["Data & Analytics", /\b(?:data|analytics|machine learning)\b/],
  ["Software Engineering", /\b(?:engineering|development|software)\b/],
  ["Product", /\bproduct\b/],
  ["People & Talent", /\b(?:people|talent)\b/],
  ["Finance & Accounting", /\b(?:finance|financial|accounting)\b/],
  ...titleCategories.filter(([category]) => category !== "Data & Analytics"),
];

const structuredFinanceCategory = "Structured Finance & Credit";
const institutionalCreditCategory = "Institutional Credit";
const roleGroups = [
  {
    id: "capital-markets",
    label: "Structured Finance & Capital Markets",
    details: [structuredFinanceCategory, "Capital Markets", "Investing & Portfolio Management"],
  },
  {
    id: "credit-risk",
    label: "Credit, Lending & Risk",
    details: [institutionalCreditCategory, "Credit Risk", "Lending & Servicing", "Fraud & Financial Crime", "Insurance & Claims"],
  },
  {
    id: "product-technology",
    label: "Product, Engineering & Data",
    details: ["Product", "Software Engineering", "Data & Analytics", "Design & Research", "Security & IT"],
  },
  {
    id: "sales-marketing",
    label: "Sales, Marketing & Partnerships",
    details: ["Sales & Partnerships", "Marketing & Communications", "Customer Success & Support"],
  },
  {
    id: "operations-corporate",
    label: "Operations & Corporate",
    details: ["Operations & Strategy", "General Management", "Finance & Accounting", "Legal & Compliance", "People & Talent", "Administration", "Other"],
  },
];

const roleGroupByDetail = new Map(roleGroups.flatMap(group => group.details.map(detail => [detail, group])));

const structuredTitle = /\b(?:structured (?:credit|finance|products?)|securiti[sz](?:ation|ed|ing)|asset[- ](?:backed|based) (?:finance|lend\w*|credit|securit\w*)|mortgage[- ]backed|warehouse lend\w*|abs|abf|clo[s]?|rmbs|cmbs)\b/i;

function roleDetail(job) {
  if (job.structured || structuredTitle.test(job.title)) return structuredFinanceCategory;
  if (job.institutionalCredit) return institutionalCreditCategory;
  const title = job.title.toLowerCase();
  const department = (job.department || "").toLowerCase();
  const titleMatch = titleCategories.slice(0, -1).find(([, pattern]) => pattern.test(title));
  const departmentMatch = departmentCategories.find(([, pattern]) => pattern.test(department));
  if (titleMatch?.[0] === "Credit Risk" && /\bfraud\b/.test(title) && !/\bcredit\b/.test(title)) {
    return "Fraud & Financial Crime";
  }
  return titleMatch?.[0] || departmentMatch?.[0] ||
    (titleCategories.at(-1)[1].test(title) ? "Data & Analytics" : "Other");
}

const companyTypeGroups = [
  {
    id: "banking",
    label: "Banking, Cards & Personal Finance",
    types: ["Banks", "Banking & cards", "Personal finance"],
  },
  {
    id: "lending",
    label: "Lending & Specialty Finance",
    types: ["Consumer lending", "Business lending", "Student lending", "Auto lending", "Auto finance", "Home equity & mortgage"],
  },
  {
    id: "capital",
    label: "Capital Markets, Investing & Insurance",
    types: ["Capital markets & investing", "Asset Managers", "Alternative Asset Managers", "Hedge Funds",
      "Rating Agencies", "Insurance", "Insurance & Reinsurance"],
  },
  {
    id: "payments",
    label: "Payments & Fintech Infrastructure",
    types: ["Payments", "Fintech infrastructure", "Fintech"],
  },
  {
    id: "digital",
    label: "Digital Assets & Crypto",
    types: ["Digital assets"],
  },
];

const companyGroupByType = new Map(companyTypeGroups.flatMap(group => group.types.map(type => [type, group.id])));
const companyTypeLabels = new Map(companyTypeGroups.map(({id, label}) => [id, label]));

// Use employer-level tags for multi-line businesses and for companies whose
// source label describes their customers more closely than the products they sell.
const companyTypeOverrides = new Map(Object.entries({
  "Affirm": ["lending", "payments"],
  "Airwallex": ["banking", "payments"],
  "Alloy": ["payments"],
  "Anchorage Digital": ["banking", "digital"],
  "Angelo, Gordon & Co., LP": ["capital"],
  "Bank of America": ["banking", "lending", "capital"],
  "BNP Paribas": ["banking", "lending", "capital"],
  "Brex": ["banking", "payments"],
  "Capital One": ["banking", "lending"],
  "Citi": ["banking", "lending", "capital"],
  "Citizens": ["banking", "lending", "capital"],
  "Cross River": ["banking", "lending", "payments"],
  "Figure": ["lending", "capital", "digital"],
  "Footprint": ["payments"],
  "Galaxy": ["capital", "digital"],
  "Goldman Sachs": ["banking", "capital"],
  "Imprint": ["banking", "payments"],
  "Lead Bank": ["banking", "lending", "payments"],
  "Lithic": ["banking", "payments"],
  "Mercury": ["banking", "payments"],
  "Modern Treasury": ["payments", "digital"],
  "MoonPay": ["payments", "digital"],
  "Nubank": ["banking", "lending"],
  "Pagaya": ["lending", "capital"],
  "Payoneer": ["payments", "lending"],
  "Rain": ["banking", "payments", "digital"],
  "Ripple": ["payments", "digital"],
  "Robinhood": ["banking", "capital", "digital"],
  "Sardine": ["payments"],
  "Securitize": ["capital", "digital"],
  "SMBC": ["banking", "lending", "capital"],
  "SoFi": ["banking", "lending", "capital"],
  "Société Générale": ["banking", "lending", "capital"],
  "Stripe": ["payments", "digital"],
  "Superstate": ["capital", "digital"],
  "Teller": ["payments"],
  "Treasury Prime": ["payments"],
  "Truist": ["banking", "lending", "capital"],
  "Upgrade": ["banking", "lending"],
  "Wealthfront": ["banking", "capital"],
  "Wise": ["banking", "payments"],
}));

function companyTypesFor(job) {
  return companyTypeOverrides.get(job.company) ?? [companyGroupByType.get(job.type) ?? "payments"];
}

function searchText(value) {
  return (value || "").normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, " ").trim();
}

const dollars = /(?:USD\s*|US\s*\$|\$)\s*(\d[\d,]*(?:\.\d+)?)\s*([km]\b)?(?:\s*(?:[-–—]|\bto\b)\s*(?:USD\s*|US\s*\$|\$)?\s*(\d[\d,]*(?:\.\d+)?)\s*([km]\b)?)?(?:\s*(\/\s*(?:hours?|hrs?|h|years?|yrs?|annum|a)\b|per\s+(?:hour|year|annum)\b|hourly\b|annually\b))?/gi;
const nonUsd = /\b(?:CAD|AUD|NZD|HKD|SGD|MXN|EUR|GBP|INR)\b|\b(?:CA|AU|NZ|HK|SG)\$|[€£₹]/i;

function dollarAmount(value, scale) {
  return Number(value.replaceAll(",", "")) * ({k: 1000, m: 1000000}[scale?.toLowerCase()] || 1);
}

function compensationBands(pay) {
  const bands = [];
  for (const text of (pay || "").split(/[·;\n]/)) {
    const amountText = text.split("•", 1)[0];
    if (nonUsd.test(amountText)) continue;
    for (const [, low, lowScale, high, highScale, unitText] of amountText.matchAll(dollars)) {
      const min = dollarAmount(low, lowScale || highScale);
      const max = high ? dollarAmount(high, highScale || lowScale) : min;
      const explicitHourly = /hour|hr|\/\s*h\b/i.test(unitText || "");
      const unit = explicitHourly || (!unitText && max < 500) ? "hourly" : "annual";
      if (min > 0 && min <= max) bands.push({min, max, unit});
    }
  }
  return bands;
}

function matchesCompensation(bands, minimum, maximum, unit) {
  return bands.some(band => band.unit === unit && band.max >= minimum && band.min <= maximum);
}
