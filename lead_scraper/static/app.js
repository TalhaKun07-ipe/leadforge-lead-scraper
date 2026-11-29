const state = {
  mode: "pipeline",
  sheet: "leads",
  leadFilter: "all",
  search: "",
  data: {
    xlsx_filename: null,
    csv_filename: null,
    leads: [],
    email_verifications: [],
    domain_verifications: [],
  },
};

const el = {
  datasetSelect: document.getElementById("datasetSelect"),
  downloadXlsxBtn: document.getElementById("downloadXlsxBtn"),
  downloadCsvBtn: document.getElementById("downloadCsvBtn"),
  statusBanner: document.getElementById("statusBanner"),
  runForm: document.getElementById("runForm"),
  runBtn: document.getElementById("runBtn"),
  localFields: document.getElementById("localFields"),
  urlsField: document.getElementById("urlsField"),
  urlsLabel: document.getElementById("urlsLabel"),
  urlsInput: document.getElementById("urlsInput"),
  categoryInput: document.getElementById("categoryInput"),
  locationInput: document.getElementById("locationInput"),
  limitInput: document.getElementById("limitInput"),
  providerSelect: document.getElementById("providerSelect"),
  scrapeDiscoveredWrap: document.getElementById("scrapeDiscoveredWrap"),
  scrapeDiscoveredCheck: document.getElementById("scrapeDiscoveredCheck"),
  requireContactWrap: document.getElementById("requireContactWrap"),
  requireContactCheck: document.getElementById("requireContactCheck"),
  smtpVerifyCheck: document.getElementById("smtpVerifyCheck"),
  outputNameInput: document.getElementById("outputNameInput"),
  formError: document.getElementById("formError"),
  kpiLeads: document.getElementById("kpiLeads"),
  kpiWebsites: document.getElementById("kpiWebsites"),
  kpiEmails: document.getElementById("kpiEmails"),
  kpiPhones: document.getElementById("kpiPhones"),
  stageStrip: document.getElementById("stageStrip"),
  st1: document.getElementById("st1"),
  st2: document.getElementById("st2"),
  st3: document.getElementById("st3"),
  st4: document.getElementById("st4"),
  badgeLeads: document.getElementById("badgeLeads"),
  badgeEmails: document.getElementById("badgeEmails"),
  badgeDomains: document.getElementById("badgeDomains"),
  leadFilterChips: document.getElementById("leadFilterChips"),
  searchInput: document.getElementById("searchInput"),
  tableHead: document.getElementById("tableHead"),
  tableBody: document.getElementById("tableBody"),
};

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function setStatus(text, kind = "") {
  el.statusBanner.textContent = text;
  el.statusBanner.className = `status-pill ${kind}`.trim();
}

function updateDownloadLinks() {
  const { xlsx_filename, csv_filename } = state.data;
  if (xlsx_filename) {
    el.downloadXlsxBtn.href = `/api/download/${encodeURIComponent(xlsx_filename)}`;
    el.downloadXlsxBtn.classList.remove("disabled");
    el.downloadXlsxBtn.setAttribute("aria-disabled", "false");
  } else {
    el.downloadXlsxBtn.href = "#";
    el.downloadXlsxBtn.classList.add("disabled");
    el.downloadXlsxBtn.setAttribute("aria-disabled", "true");
  }

  if (csv_filename) {
    el.downloadCsvBtn.href = `/api/download/${encodeURIComponent(csv_filename)}`;
    el.downloadCsvBtn.classList.remove("disabled");
    el.downloadCsvBtn.setAttribute("aria-disabled", "false");
  } else {
    el.downloadCsvBtn.href = "#";
    el.downloadCsvBtn.classList.add("disabled");
    el.downloadCsvBtn.setAttribute("aria-disabled", "true");
  }
}

function updateKpis() {
  const leads = state.data.leads || [];
  const emails = state.data.email_verifications || [];
  const domains = state.data.domain_verifications || [];

  el.kpiLeads.textContent = String(leads.length);
  el.kpiWebsites.textContent = String(leads.filter((l) => Boolean(l.website)).length);
  el.kpiEmails.textContent = String(leads.filter((l) => Boolean(l.primary_email)).length);
  el.kpiPhones.textContent = String(leads.filter((l) => (l.phones || []).length > 0).length);

  el.badgeLeads.textContent = String(leads.length);
  el.badgeEmails.textContent = String(emails.length);
  el.badgeDomains.textContent = String(domains.length);
}

function renderTable() {
  const q = state.search.trim().toLowerCase();
  el.leadFilterChips.classList.toggle("hidden", state.sheet !== "leads");

  if (state.sheet === "leads") {
    el.tableHead.innerHTML = `
      <tr>
        <th>Shop / Company</th>
        <th>First Name</th>
        <th>Last Name</th>
        <th>Website</th>
        <th>Primary Email</th>
        <th>Status</th>
        <th>Phone Numbers</th>
        <th>City</th>
        <th>Source</th>
      </tr>
    `;
    const rows = (state.data.leads || []).filter((lead) => {
      if (state.leadFilter === "has_email" && !lead.primary_email) return false;
      if (state.leadFilter === "has_phone" && !(lead.phones || []).length) return false;
      if (state.leadFilter === "has_website" && !lead.website) return false;
      if (!q) return true;
      const haystack = [
        lead.company_name,
        lead.first_name,
        lead.last_name,
        lead.category,
        lead.website,
        lead.primary_email,
        (lead.phones || []).join(" "),
        lead.address,
        lead.city,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });

    if (!rows.length) {
      el.tableBody.innerHTML = `<tr><td colspan="9" class="empty-state">No matching leads found.</td></tr>`;
      return;
    }

    el.tableBody.innerHTML = rows
      .map((lead) => {
        const status = (lead.email_status || "unverified").toLowerCase();
        const websiteCell = lead.website
          ? `<a class="link mono" href="${escapeHtml(lead.website)}" target="_blank" rel="noopener noreferrer">${escapeHtml(lead.domain || lead.website)}</a>`
          : `<span class="text-muted">—</span>`;
        const emailCell = lead.primary_email
          ? `<span class="mono">${escapeHtml(lead.primary_email)}</span>`
          : `<span>—</span>`;
        const phonesCell = (lead.phones || []).length
          ? `<span class="mono">${escapeHtml(lead.phones.join(", "))}</span>`
          : `<span>—</span>`;
        return `
          <tr>
            <td><strong>${escapeHtml(lead.company_name)}</strong></td>
            <td>${escapeHtml(lead.first_name || "—")}</td>
            <td>${escapeHtml(lead.last_name || "—")}</td>
            <td>${websiteCell}</td>
            <td>${emailCell}</td>
            <td><span class="badge badge-${escapeHtml(status)}">${escapeHtml(status)}</span></td>
            <td>${phonesCell}</td>
            <td>${escapeHtml(lead.city || "—")}</td>
            <td>${escapeHtml(lead.source || "—")}</td>
          </tr>
        `;
      })
      .join("");
    return;
  }

  if (state.sheet === "emails") {
    el.tableHead.innerHTML = `
      <tr>
        <th>Email</th>
        <th>Company</th>
        <th>Status</th>
        <th>Reason</th>
        <th>Provider</th>
        <th>MX Active</th>
        <th>SPF</th>
        <th>Role-Based</th>
      </tr>
    `;
    const rows = (state.data.email_verifications || []).filter((ev) => {
      if (!q) return true;
      return `${ev.email} ${ev.company} ${ev.mail_provider} ${ev.status}`.toLowerCase().includes(q);
    });
    if (!rows.length) {
      el.tableBody.innerHTML = `<tr><td colspan="8" class="empty-state">No email verification records.</td></tr>`;
      return;
    }
    el.tableBody.innerHTML = rows
      .map((ev) => {
        const status = (ev.status || "unknown").toLowerCase();
        return `
          <tr>
            <td class="mono">${escapeHtml(ev.email)}</td>
            <td>${escapeHtml(ev.company || "—")}</td>
            <td><span class="badge badge-${escapeHtml(status)}">${escapeHtml(status)}</span></td>
            <td>${escapeHtml(ev.reason || "—")}</td>
            <td>${escapeHtml(ev.mail_provider || "—")}</td>
            <td>${ev.domain_has_mx ? "Yes" : "No"}</td>
            <td>${ev.has_spf ? "Yes" : "No"}</td>
            <td>${ev.is_role_based ? "Yes" : "No"}</td>
          </tr>
        `;
      })
      .join("");
    return;
  }

  el.tableHead.innerHTML = `
    <tr>
      <th>Domain</th>
      <th>Resolves</th>
      <th>Has MX</th>
      <th>Mail Provider</th>
      <th>MX Records</th>
      <th>Has SPF</th>
      <th>Error</th>
    </tr>
  `;
  const rows = (state.data.domain_verifications || []).filter((dv) => {
    if (!q) return true;
    return `${dv.domain} ${dv.mail_provider} ${(dv.mx_records || []).join(" ")}`.toLowerCase().includes(q);
  });
  if (!rows.length) {
    el.tableBody.innerHTML = `<tr><td colspan="7" class="empty-state">No domain checks recorded.</td></tr>`;
    return;
  }
  el.tableBody.innerHTML = rows
    .map(
      (dv) => `
      <tr>
        <td class="mono">${escapeHtml(dv.domain)}</td>
        <td>${dv.resolves ? "Yes" : "No"}</td>
        <td>${dv.has_mx ? "Yes" : "No"}</td>
        <td>${escapeHtml(dv.mail_provider || "—")}</td>
        <td class="mono">${escapeHtml((dv.mx_records || []).join(", ") || "—")}</td>
        <td>${dv.has_spf ? "Yes" : "No"}</td>
        <td>${escapeHtml(dv.error || "—")}</td>
      </tr>
    `
    )
    .join("");
}

function applyDataset(dataset) {
  state.data = dataset;
  updateDownloadLinks();
  updateKpis();
  const st = dataset.stage_stats;
  if (st && st.stage1_discovered > 0) {
    el.st1.textContent = String(st.stage1_discovered);
    el.st2.textContent = String(st.stage2_working_websites);
    el.st3.textContent = String(st.stage3_pages_crawled);
    el.st4.textContent = String(st.stage4_final_leads);
    el.stageStrip.classList.remove("hidden");
  } else {
    el.stageStrip.classList.add("hidden");
  }
  renderTable();
}

async function refreshDatasets(selectFilename = null) {
  const resp = await fetch("/api/datasets");
  const json = await resp.json();
  const datasets = json.datasets || [];
  if (!datasets.length) {
    el.datasetSelect.innerHTML = `<option value="">No saved spreadsheets yet</option>`;
    return;
  }
  el.datasetSelect.innerHTML = datasets
    .map(
      (d) =>
        `<option value="${escapeHtml(d.filename)}">${escapeHtml(d.filename)} (${escapeHtml(d.modified_at)})</option>`
    )
    .join("");

  const target = selectFilename || datasets[0].filename;
  el.datasetSelect.value = target;
  await loadDataset(target);
}

async function loadDataset(filename) {
  if (!filename) return;
  setStatus(`Loading ${filename}...`, "running");
  try {
    const resp = await fetch(`/api/datasets/${encodeURIComponent(filename)}`);
    if (!resp.ok) throw new Error("Failed to load spreadsheet");
    const dataset = await resp.json();
    applyDataset(dataset);
    setStatus(`Loaded ${filename}`, "done");
  } catch (err) {
    setStatus(err.message, "error");
  }
}

function switchMode(mode) {
  state.mode = mode;
  document.querySelectorAll(".mode-tab").forEach((btn) => {
    const active = btn.dataset.mode === mode;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });

  if (mode === "pipeline") {
    el.localFields.classList.remove("hidden");
    el.urlsField.classList.add("hidden");
    el.scrapeDiscoveredWrap.classList.remove("hidden");
    el.requireContactWrap.classList.remove("hidden");
  } else if (mode === "scrape") {
    el.localFields.classList.add("hidden");
    el.urlsField.classList.remove("hidden");
    el.urlsLabel.textContent = "Company Websites or Domains (one per line)";
    el.urlsInput.placeholder = "stripe.com\nhttps://linear.app";
    el.scrapeDiscoveredWrap.classList.add("hidden");
    el.requireContactWrap.classList.remove("hidden");
  } else {
    el.localFields.classList.add("hidden");
    el.urlsField.classList.remove("hidden");
    el.urlsLabel.textContent = "Emails or Domains to Verify (one per line)";
    el.urlsInput.placeholder = "alice@stripe.com\npython.org";
    el.scrapeDiscoveredWrap.classList.add("hidden");
    el.requireContactWrap.classList.add("hidden");
  }
}

document.querySelectorAll(".mode-tab").forEach((btn) => {
  btn.addEventListener("click", () => switchMode(btn.dataset.mode));
});

document.querySelectorAll(".sheet-tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.sheet = btn.dataset.sheet;
    document.querySelectorAll(".sheet-tab").forEach((tab) => {
      const active = tab.dataset.sheet === state.sheet;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
    });
    renderTable();
  });
});

el.leadFilterChips.addEventListener("click", (e) => {
  const btn = e.target.closest(".chip");
  if (!btn) return;
  state.leadFilter = btn.dataset.filter;
  el.leadFilterChips.querySelectorAll(".chip").forEach((c) => {
    c.classList.toggle("active", c === btn);
  });
  renderTable();
});

el.searchInput.addEventListener("input", () => {
  state.search = el.searchInput.value;
  renderTable();
});

el.datasetSelect.addEventListener("change", () => {
  if (el.datasetSelect.value) {
    loadDataset(el.datasetSelect.value);
  }
});

el.runForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  el.formError.classList.add("hidden");

  const lines = el.urlsInput.value
    .split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean);

  const payload = {
    mode: state.mode,
    category: el.categoryInput.value.trim(),
    location: el.locationInput.value.trim(),
    limit: Number(el.limitInput.value) || 15,
    provider: el.providerSelect.value,
    urls: state.mode === "verify" ? lines.filter((x) => !x.includes("@")) : lines,
    emails: state.mode === "verify" ? lines.filter((x) => x.includes("@")) : [],
    scrape_discovered: el.scrapeDiscoveredCheck.checked,
    require_contact: el.requireContactCheck.checked,
    smtp_verify: el.smtpVerifyCheck.checked,
    output_name: el.outputNameInput.value.trim(),
  };

  el.runBtn.disabled = true;
  setStatus("Running discovery & scraper...", "running");

  try {
    const resp = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const json = await resp.json();
    if (!resp.ok) {
      throw new Error(json.detail || "Job failed");
    }
    applyDataset(json);
    await refreshDatasets(json.xlsx_filename);
    setStatus(`Exported ${json.xlsx_filename}`, "done");
  } catch (err) {
    el.formError.textContent = err.message;
    el.formError.classList.remove("hidden");
    setStatus("Error", "error");
  } finally {
    el.runBtn.disabled = false;
  }
});

refreshDatasets();
