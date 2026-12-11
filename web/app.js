"use strict";

const byId = (id) => document.getElementById(id);
const state = { dataset: "iso2022", controls: [], implementation: {}, filter: "all", report: null, revision: 0, loading: false, analyzing: false, loadToken: 0, useSavedDrafts: true };
// A new namespace keeps prototype assessments out of this release.
const storageKey = (dataset, version = "v2") => `iso27001-gap-analyzer:${dataset}:${version}`;

function message(text, kind = "") {
  const element = byId("message");
  element.textContent = text;
  element.className = `message ${kind}`;
  element.hidden = !text;
}

async function request(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request could not be completed.");
  return data;
}

function updateButtons() {
  const busy = state.loading || state.analyzing;
  byId("analyze-button").disabled = busy || !state.controls.length;
  byId("analyze-button").textContent = state.analyzing ? "Analyzing…" : "Run analysis →";
  byId("dataset").disabled = busy;
  byId("import-button").disabled = busy || !state.controls.length;
  byId("reset-button").disabled = busy;
  byId("download-json").disabled = busy || !state.report;
  byId("download-md").disabled = busy || !state.report;
}

function saveDraft() {
  try {
    if (!state.useSavedDrafts) throw new Error("Browser storage could not be cleared.");
    localStorage.setItem(storageKey(state.dataset), JSON.stringify(state.implementation));
    byId("saved-note").textContent = "Saved in this browser";
  } catch {
    byId("saved-note").textContent = "Session only · download to keep a copy";
  }
}

function invalidateReport() {
  state.revision += 1;
  state.report = null;
  byId("analysis-state").textContent = "Changes ready to analyze";
  byId("analysis-state").classList.add("dirty");
  byId("export-note").textContent = "Run analysis to include your latest changes in the report.";
  updateButtons();
}

function updateSummary() {
  const total = state.controls.length;
  const implemented = state.controls.filter((control) => state.implementation[control.id] === true).length;
  const percent = total ? Math.round(implemented / total * 100) : 0;
  byId("total-count").textContent = total;
  byId("implemented-count").textContent = implemented;
  byId("gaps-count").textContent = total - implemented;
  byId("coverage-count").textContent = percent;
  byId("coverage-fraction").textContent = `${implemented} of ${total}`;
  byId("coverage-progress").value = percent;
  byId("all-filter-count").textContent = total;
  byId("gaps-filter-count").textContent = total - implemented;
  byId("implemented-filter-count").textContent = implemented;
}

function renderControls(focusedId) {
  const query = byId("search").value.trim().toLocaleLowerCase();
  const visible = state.controls.filter((control) => {
    const implemented = state.implementation[control.id] === true;
    if (state.filter === "gaps" && implemented) return false;
    if (state.filter === "implemented" && !implemented) return false;
    return `${control.id} ${control.title} ${control.domain || ""}`.toLocaleLowerCase().includes(query);
  });
  const body = byId("controls-body");
  const fragment = document.createDocumentFragment();
  let refocus;
  visible.forEach((control, index) => {
    const implemented = state.implementation[control.id] === true;
    const row = document.createElement("tr");
    const checkboxCell = document.createElement("td");
    checkboxCell.className = "checkbox-column";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.className = "control-checkbox";
    checkbox.id = `control-${index}`;
    checkbox.dataset.controlId = control.id;
    checkbox.checked = implemented;
    checkbox.disabled = state.loading;
    checkbox.setAttribute("aria-label", `Mark ${control.id} ${control.title} as implemented`);
    checkboxCell.append(checkbox);
    const nameCell = document.createElement("td");
    const label = document.createElement("label");
    label.className = "control-label";
    label.htmlFor = checkbox.id;
    const id = document.createElement("span");
    id.className = "control-id";
    id.textContent = control.id;
    label.append(id, document.createTextNode(control.title || "Untitled control"));
    nameCell.append(label);
    const domainCell = document.createElement("td");
    domainCell.className = "domain-column";
    const domain = document.createElement("span");
    domain.className = "domain-tag";
    domain.textContent = control.domain || "General";
    domainCell.append(domain);
    const statusCell = document.createElement("td");
    statusCell.className = "status-column";
    const status = document.createElement("span");
    status.className = `status-tag ${implemented ? "done" : "gap"}`;
    status.textContent = implemented ? "Implemented" : "Open gap";
    statusCell.append(status);
    row.append(checkboxCell, nameCell, domainCell, statusCell);
    fragment.append(row);
    if (focusedId === control.id) refocus = checkbox;
  });
  body.replaceChildren(fragment);
  if (refocus) refocus.focus({ preventScroll: true });
  byId("empty-state").hidden = visible.length > 0 || state.loading;
  byId("visible-count").textContent = `Showing ${visible.length} of ${state.controls.length} controls`;
}

function normalizeImplementation(value) {
  let candidate = value;
  // Accept both an implementation file and a report downloaded from this page.
  if (candidate && !Array.isArray(candidate) && Array.isArray(candidate.results)) {
    const result = {};
    for (const row of candidate.results) {
      if (!row || typeof row.id !== "string" || typeof row.implemented !== "boolean") {
        throw new Error("The report contains invalid implementation results.");
      }
      Object.defineProperty(result, row.id, { value: row.implemented, enumerable: true, writable: true, configurable: true });
    }
    return result;
  }
  if (candidate && !Array.isArray(candidate) && Array.isArray(candidate.controls)) candidate = candidate.controls;
  if (Array.isArray(candidate)) {
    if (!candidate.every((id) => typeof id === "string")) throw new Error("Control lists must contain only control IDs as strings.");
    return Object.fromEntries(candidate.map((id) => [id, true]));
  }
  if (!candidate || typeof candidate !== "object") throw new Error("Use a JSON control list or a map of control IDs to true or false.");
  if (!Object.values(candidate).every((value) => typeof value === "boolean")) throw new Error("Each implementation value must be true or false.");
  return candidate;
}

async function loadDataset({ restoreDraft = true } = {}) {
  const token = ++state.loadToken;
  state.dataset = byId("dataset").value;
  state.loading = true;
  state.report = null;
  state.revision += 1;
  state.controls = [];
  state.implementation = {};
  message("");
  byId("analysis-state").textContent = "Loading controls…";
  byId("analysis-state").classList.remove("dirty");
  byId("export-note").textContent = "Run analysis to include your latest changes in the report.";
  updateSummary();
  updateButtons();
  renderControls();
  try {
    const data = await request(`/api/catalog?dataset=${encodeURIComponent(state.dataset)}`);
    if (token !== state.loadToken) return;
    state.controls = data.controls;
    const blank = Object.fromEntries(state.controls.map((control) => [control.id, false]));
    state.implementation = state.dataset === "sample" ? { ...blank, ...data.implementation } : blank;
    try {
      if (!state.useSavedDrafts) throw new Error("Browser storage could not be cleared.");
      const saved = restoreDraft ? localStorage.getItem(storageKey(state.dataset)) : null;
      if (saved) {
        state.implementation = { ...Object.fromEntries(state.controls.map((control) => [control.id, false])), ...normalizeImplementation(JSON.parse(saved)) };
        byId("saved-note").textContent = "Restored from this browser";
      } else byId("saved-note").textContent = "Changes stay in this browser";
    } catch {
      byId("saved-note").textContent = "Session only · download to keep a copy";
    }
    byId("dataset-note").textContent = state.dataset === "sample" ? "Demo data from the repository. These five example controls are for trying the analyzer." : "Use the included 2022 catalog as your starting point. Mark the controls you have implemented.";
    state.loading = false;
    updateSummary();
    renderControls();
    updateButtons();
    await analyze();
  } catch (error) {
    if (token !== state.loadToken) return;
    state.loading = false;
    message(`Could not load the control set. ${error.message}`, "error");
    byId("analysis-state").textContent = "Unable to connect";
    updateSummary();
    updateButtons();
  }
}

async function resetAssessment() {
  if (state.loading || state.analyzing) return;
  if (!window.confirm("Reset this assessment? This removes saved ISO 27001 and demo drafts in this browser and starts a blank 93-control assessment. Downloaded reports are kept.")) return;
  let storageCleared = true;
  for (const dataset of ["iso2022", "sample"]) {
    for (const version of ["v1", "v2"]) {
      try {
        localStorage.removeItem(storageKey(dataset, version));
      } catch {
        storageCleared = false;
      }
    }
  }
  // If storage is blocked, do not restore an uncleared draft later in this session.
  state.useSavedDrafts = storageCleared;
  byId("dataset").value = "iso2022";
  byId("search").value = "";
  byId("import-file").value = "";
  state.filter = "all";
  document.querySelectorAll("[data-filter]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.filter === "all")));
  await loadDataset({ restoreDraft: false });
  if (!storageCleared) {
    const existing = byId("message").textContent;
    message(`${existing ? `${existing} ` : ""}Browser storage could not be cleared. Old drafts will be ignored for this session, but may return after reloading.`, existing ? "error" : "warning");
  } else if (state.report) {
    message("Assessment reset. All 93 controls are unimplemented and the new analysis is ready.");
  }
}

async function analyze() {
  if (state.analyzing || state.loading || !state.controls.length) return;
  const revision = state.revision;
  state.analyzing = true;
  message("");
  byId("analysis-state").textContent = "Analyzing…";
  updateButtons();
  try {
    const report = await request("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dataset: state.dataset, implementation: state.implementation }) });
    if (revision !== state.revision) {
      byId("analysis-state").textContent = "Changes ready to analyze";
      return;
    }
    state.report = report;
    byId("analysis-state").textContent = state.dataset === "sample" ? "Demo analysis complete" : "Analysis up to date";
    byId("analysis-state").classList.remove("dirty");
    byId("export-note").textContent = "Your latest analysis is ready. Download a report for your next review.";
    if (report.warnings && report.warnings.length) message(report.warnings.join(" "), "warning");
  } catch (error) {
    state.report = null;
    byId("analysis-state").textContent = "Analysis failed";
    message(`Could not run the analysis. ${error.message}`, "error");
  } finally {
    state.analyzing = false;
    updateButtons();
  }
}

function download(kind) {
  if (!state.report) return;
  const { markdown, ...report } = state.report;
  const text = kind === "md" ? markdown : JSON.stringify(report, null, 2);
  const blob = new Blob([text], { type: kind === "md" ? "text/markdown;charset=utf-8" : "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `iso27001-${state.dataset}-gap-report.${kind}`;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

byId("controls-body").addEventListener("change", (event) => {
  const checkbox = event.target;
  if (!(checkbox instanceof HTMLInputElement) || !checkbox.dataset.controlId) return;
  state.implementation[checkbox.dataset.controlId] = checkbox.checked;
  invalidateReport();
  saveDraft();
  updateSummary();
  renderControls(checkbox.dataset.controlId);
});
document.querySelectorAll("[data-filter]").forEach((button) => button.addEventListener("click", () => {
  state.filter = button.dataset.filter;
  document.querySelectorAll("[data-filter]").forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
  renderControls();
}));
byId("search").addEventListener("input", () => renderControls());
byId("dataset").addEventListener("change", loadDataset);
byId("analyze-button").addEventListener("click", analyze);
byId("reset-button").addEventListener("click", resetAssessment);
byId("import-button").addEventListener("click", () => byId("import-file").click());
byId("import-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const dataset = state.dataset;
  const loadToken = state.loadToken;
  try {
    if (file.size > 1024 * 1024) throw new Error("Choose a JSON file smaller than 1 MB.");
    const imported = normalizeImplementation(JSON.parse(await file.text()));
    if (dataset !== state.dataset || loadToken !== state.loadToken || state.loading) throw new Error("The assessment changed. Import the file again into the selected set.");
    state.implementation = { ...Object.fromEntries(state.controls.map((control) => [control.id, false])), ...imported };
    invalidateReport();
    saveDraft();
    updateSummary();
    renderControls();
    await analyze();
  } catch (error) {
    message(`Could not import the file. ${error.message}`, "error");
  } finally {
    event.target.value = "";
  }
});
byId("download-md").addEventListener("click", () => download("md"));
byId("download-json").addEventListener("click", () => download("json"));
byId("dataset").value = "iso2022";
loadDataset();
