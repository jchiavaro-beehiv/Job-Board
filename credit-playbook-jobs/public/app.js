"use strict";
const byId = id => document.getElementById(id);
const defaultSort = "relevant";
const state = { jobs: [], limit: 24, ready: false, legacyRole: null };
const dates = new Intl.DateTimeFormat("en-US", {dateStyle: "medium", timeZone: "UTC"});
const count = new Intl.NumberFormat("en-US");
const filterForm = byId("filters");
const sortInput = byId("sort");
const legacyRoles = new Map([
  ["structured-finance", structuredFinanceCategory],
  ["institutional-credit", institutionalCreditCategory],
]);

function prepareJob(job) {
  const detail = roleDetail(job);
  const group = roleGroupByDetail.get(detail);
  const companyTypes = companyTypesFor(job);
  const companyLabels = companyTypes.map(id => companyTypeLabels.get(id));
  return {
    ...job,
    detail,
    group,
    companyTypes,
    companyLabels,
    companySearch: searchText(job.company),
    titleSearch: searchText(job.title),
    searchable: searchText([job.title, job.company, job.type, ...companyLabels, group.label, detail, job.department, job.location, job.description].join(" ")),
    compensation: compensationBands(job.pay),
  };
}

function renderJob(job) {
  const card = byId("job-template").content.cloneNode(true);
  const fill = (selector, value) => {
    const node = card.querySelector(selector);
    node.textContent = value;
    node.hidden = !value;
    return node;
  };
  fill(".company", job.company);
  const companyTypeTag = card.querySelector(".company-type");
  companyTypeTag.replaceWith(...job.companyLabels.map(label => {
    const tag = companyTypeTag.cloneNode(false);
    tag.textContent = label;
    return tag;
  }));
  fill(".role-category", job.group.label);
  fill("h3", job.title);
  fill(".job-meta", [job.location, job.mode && !job.location.toLowerCase().includes(job.mode.toLowerCase()) ? job.mode : ""].filter(Boolean).join(" · "));
  fill(".description", job.description);
  fill(".date", job.posted ? "Posted " + dates.format(new Date(job.posted)) : "");
  const salary = fill(".salary", job.pay || "Pay not disclosed");
  salary.classList.toggle("missing", !job.pay);
  const link = card.querySelector(".apply");
  link.href = job.url;
  link.setAttribute("aria-label", "View " + job.title + " at " + job.company);
  return card;
}

function textMatchRank(job, query) {
  if (!query) return 0;
  if (job.companySearch === query || job.titleSearch === query) return 3;
  if (job.companySearch.startsWith(query) || job.titleSearch.startsWith(query)) return 2;
  return job.companySearch.includes(query) || job.titleSearch.includes(query) ? 1 : 0;
}

function render() {
  if (!state.ready) return;

  const search = byId("search").value;
  const query = searchText(search);
  const terms = query ? query.split(" ") : [];
  const company = byId("company").value;
  const type = byId("type").value;
  const category = byId("scope").value;
  const mode = byId("mode").value;
  const pay = byId("pay").checked;
  const unit = byId("pay-unit").value;
  const minInput = byId("min-pay");
  const maxInput = byId("max-pay");
  const min = minInput.valueAsNumber;
  const max = maxInput.valueAsNumber;
  const lower = Number.isNaN(min) ? 0 : min;
  const upper = Number.isNaN(max) ? Infinity : max;
  const rangeActive = Boolean(minInput.value || maxInput.value);
  const invalid = !minInput.validity.valid || !maxInput.validity.valid || lower > upper;
  const rangeHint = byId("pay-help");
  rangeHint.textContent = invalid
    ? "Enter a valid range. Minimum pay must be at or below maximum pay."
    : "Shows employer-listed USD ranges that overlap your range.";
  rangeHint.classList.toggle("invalid", invalid);

  const matching = invalid ? [] : state.jobs.filter(job =>
    terms.every(term => /^(?:abs|abf|clo|clos|mbs|rmbs|cmbs)$/.test(term)
      ? job.searchable.split(" ").includes(term)
      : job.searchable.includes(term)) &&
    (!company || job.company === company) &&
    (!type || job.companyTypes.includes(type)) &&
    (!category || job.group.id === category) &&
    (!state.legacyRole || job.detail === legacyRoles.get(state.legacyRole)) &&
    (!mode || job.mode === mode) &&
    (!pay || job.pay) &&
    (!rangeActive || matchesCompensation(job.compensation, lower, upper, unit))
  );

  const alpha = (a, b) => a.company.localeCompare(b.company) || a.title.localeCompare(b.title);
  const recent = (a, b) => b.posted.localeCompare(a.posted);
  if (sortInput.value === "company") matching.sort(alpha);
  else if (sortInput.value === "recent") matching.sort((a, b) => recent(a, b) || alpha(a, b));
  else matching.sort((a, b) =>
    textMatchRank(b, query) - textMatchRank(a, query) ||
    Number(b.focus) - Number(a.focus) || recent(a, b) || alpha(a, b)
  );

  const employers = new Set(matching.map(job => job.company)).size;
  let status = matching.length
    ? count.format(matching.length) + (matching.length === 1 ? " role" : " roles") + " at " + count.format(employers) + (employers === 1 ? " employer" : " employers")
    : "No roles match these filters.";
  if (invalid) status = "Check the compensation range to see matching roles.";
  const legacyDetail = legacyRoles.get(state.legacyRole);
  byId("status").textContent = legacyDetail ? status + " · " + legacyDetail : status;
  byId("show-category").hidden = !legacyDetail;
  byId("jobs").replaceChildren(...matching.slice(0, state.limit).map(renderJob));
  byId("more").hidden = matching.length <= state.limit;
  byId("reset").hidden = !(search || company || type || category || mode || pay || rangeActive || invalid ||
    unit !== "annual" || sortInput.value !== defaultSort);
}

function updateResults(event) {
  if (event?.target === byId("scope")) state.legacyRole = null;
  const url = new URL(window.location.href);
  const activeRole = state.legacyRole || byId("scope").value;
  if (activeRole) url.searchParams.set("role", activeRole);
  else url.searchParams.delete("role");
  if (url.href !== window.location.href) window.history.replaceState(null, "", url);
  state.limit = 24;
  render();
}

filterForm.addEventListener("submit", event => event.preventDefault());
filterForm.addEventListener("input", updateResults);
sortInput.addEventListener("change", updateResults);
byId("more").addEventListener("click", () => {
  state.limit += 24;
  render();
});
byId("show-category").addEventListener("click", () => {
  state.legacyRole = null;
  updateResults();
  byId("scope").focus();
});
byId("reset").addEventListener("click", () => {
  state.legacyRole = null;
  filterForm.reset();
  sortInput.value = defaultSort;
  updateResults();
  byId("search").focus();
});

function addOptions(id, field) {
  const options = [...new Set(state.jobs.map(job => job[field]))];
  options.sort((a, b) => a.localeCompare(b));
  for (const value of options) byId(id).append(new Option(value, value));
}

async function loadJobs(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error("Jobs could not be loaded");
  return response.json();
}

function combineJobs(...feeds) {
  const jobsByLink = new Map();
  for (const job of feeds.flat()) {
    const link = new URL(job.url);
    const greenhouseId = link.searchParams.get("gh_jid") ||
      (link.hostname.endsWith(".greenhouse.io") ? link.pathname.match(/\/jobs\/(\d+)\/?$/)?.[1] : null);
    const hostedId = ["jobs.ashbyhq.com", "jobs.lever.co"].includes(link.hostname)
      ? link.pathname.match(/\/([a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})(?:\/apply)?\/?$/i)?.[1]?.toLowerCase()
      : null;
    const key = greenhouseId ? "greenhouse:" + greenhouseId
      : hostedId ? link.hostname + ":" + hostedId
      : link.origin + link.pathname.replace(/\/$/, "");
    jobsByLink.set(key, job);
  }
  return [...jobsByLink.values()];
}

Promise.all([loadJobs("jobs.json"), loadJobs("structured-jobs.json"), loadJobs("gap-jobs.json")])
  .then(([data, institutional, gap]) => {
    state.jobs = combineJobs(gap.jobs, data.jobs, institutional.jobs).map(prepareJob);
    addOptions("company", "company");
    const typeInput = byId("type");
    for (const {id, label} of companyTypeGroups) typeInput.append(new Option(label, id));
    const scopeInput = byId("scope");
    for (const group of roleGroups) scopeInput.append(new Option(group.label, group.id));
    const initialRole = new URLSearchParams(window.location.search).get("role");
    if (legacyRoles.has(initialRole)) {
      state.legacyRole = initialRole;
      scopeInput.value = roleGroupByDetail.get(legacyRoles.get(initialRole)).id;
    } else if (roleGroups.some(group => group.id === initialRole)) {
      scopeInput.value = initialRole;
    }
    byId("checked").textContent = "Fintech feeds checked " + dates.format(new Date(data.checkedAt)) +
      " · Institutional feeds checked " + dates.format(new Date(institutional.checkedAt)) + ".";
    state.ready = true;
    render();
  }).catch(() => {
    byId("status").textContent = "Jobs couldn’t load. Refresh the page to try again.";
  });
