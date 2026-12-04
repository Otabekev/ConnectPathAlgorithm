"use strict";

if (personalMode) runPersonalDashboard();

async function runPersonalDashboard() {
  const panel = $("#personal-panel");
  const controls = $("#personal-controls");
  const status = $("#personal-status");
  const importForm = $("#import-form");
  const profileForm = $("#profile-form");
  const relationshipForm = $("#relationship-form");
  const fields = profileForm.elements;
  const importFields = importForm.elements;
  const confirmButton = $("#confirm-import");
  let data;
  let draft = null;

  function discardPreview() {
    draft = null;
    $("#import-preview").hidden = true;
    $("#preview-report").replaceChildren();
  }

  function formatChanged() {
    const linkedin = importFields.kind.value === "linkedin";
    panel.querySelectorAll("[data-custom]").forEach((element) => { element.hidden = linkedin; });
    $("#import-hint").textContent = linkedin
      ? "First add or select the exporting account owner under People and account owner. Prefer profile URLs to match repeat imports."
      : "Reuse a dataset label for repeat exports with the same person IDs. Pick a new label for unrelated IDs.";
  }

  function fillProfile() {
    const profile = data.profiles.find((p) => p.id === Number(fields.id.value));
    for (const key of ["name", "company", "position", "profile_url"]) {
      fields[key].value = profile?.[key] ?? "";
    }
    $("#select-owner").disabled = !profile;
    $("#delete-profile").disabled = !profile;
  }

  async function loadManagement(selected) {
    data = await api("/api/manage");
    const names = new Map(data.profiles.map((p) => [p.id, p.name]));
    const options = data.profiles.map((p) =>
      '<option value="' + p.id + '">' + esc(p.name) + " (#" + p.id + ")</option>").join("");
    fields.id.innerHTML = '<option value="">New profile</option>' + options;
    fields.id.value = String(selected ?? "");
    if (!fields.id.value) fields.id.value = "";
    fillProfile();
    for (const endpoint of ["source", "target"]) {
      relationshipForm.elements[endpoint].innerHTML = '<option value="">Select a person</option>' + options;
    }
    $("#owner-status").textContent = data.owner_id
      ? "Account owner: " + names.get(data.owner_id) : "Select an account owner to set the default starting person.";
    const origins = new Map();
    for (const item of data.evidence) {
      const key = item.source + ":" + item.target;
      const labels = origins.get(key) ?? [];
      labels.push(item.origin + (item.connected_on ? " · " + item.connected_on : ""));
      origins.set(key, labels);
    }
    $("#relationships").innerHTML = data.relationships.length
      ? data.relationships.map((edge) => {
        const key = edge.source + ":" + edge.target;
        const a = names.get(edge.source);
        const b = names.get(edge.target);
        const label = a + " and " + b;
        return '<form class="personal-edge" data-source="' + edge.source + '" data-target="' + edge.target + '">' +
          '<span><b>' + esc(a) + '</b> ↔ <b>' + esc(b) + '</b><small>' +
          esc((origins.get(key) ?? []).join(", ")) + (edge.estimated ? " · default strength" : "") +
          '</small></span><label>Strength <input type="number" name="strength" min="1" max="10" required value="' +
          edge.strength + '" aria-label="' + esc("Strength for " + label) + '"></label>' +
          '<button class="secondary">Update</button><button class="ghost" type="button" data-remove>Remove</button></form>';
      }).join("")
      : '<p class="hint">No known relationships yet.</p>';
  }

  function send(path, method, body) {
    return api("/api/" + path, { method, ...(body === undefined ? {} : {
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }) });
  }

  async function refresh(selected) {
    discardPreview();
    await loadManagement(selected);
    hideProfile();
    setTarget(null);
    clearRouteResults();
    state.searchMatchIds = null;
    $("#search-results").replaceChildren();
    const owner = data.profiles.find((p) => p.id === data.owner_id);
    if (owner) await setSource(owner, { rerun: false });
    else {
      state.source = null;
      sourcePicker.set(null);
      await loadGraph(null);
    }
  }

  let busy = false;
  async function act(task) {
    if (busy) return;
    busy = true;
    controls.inert = true;
    status.textContent = "";
    try {
      await task();
    } catch (err) {
      status.textContent = err.message;
    } finally {
      busy = false;
      controls.inert = false;
    }
  }

  async function readCsv(input) {
    const file = input.files[0];
    if (!file) return "";
    if (file.size > 2_000_000) throw new Error(file.name + " exceeds 2 MB.");
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    } catch {
      throw new Error(file.name + " must be a UTF-8 CSV file.");
    }
  }

  importForm.addEventListener("change", () => { discardPreview(); formatChanged(); });
  importForm.addEventListener("input", discardPreview);
  importForm.addEventListener("submit", (event) => {
    event.preventDefault();
    act(async () => {
      discardPreview();
      const kind = importFields.kind.value;
      const input = {
        kind, dataset: importFields.dataset.value,
        people_csv: await readCsv(importFields.people),
        edges_csv: kind === "custom" ? await readCsv(importFields.edges) : "",
        owner_key: kind === "custom" ? importFields.owner_key.value : null,
        owner_id: kind === "linkedin" ? data.owner_id : null,
      };
      const report = await send("import/preview", "POST", input);
      const summary = [
        report.valid_profiles + " valid profile rows",
        report.duplicate_candidates.length + " duplicate profile candidates",
        report.valid_relationships + " valid relationship rows",
        report.duplicate_relationships + " duplicate relationships",
        report.invalid_rows + " invalid rows",
      ];
      const list = (items) => "<ul>" + items.map((item) => "<li>" + esc(item) + "</li>").join("") + "</ul>";
      $("#preview-report").innerHTML = list(summary) + "<p>Missing optional fields</p>" +
        list(Object.entries(report.missing).map(([key, value]) => key.replaceAll("_", " ") + " · " + value)) +
        (report.errors.length ? "<p>Correct these validation errors before importing.</p>" + list(report.errors) : "") +
        (report.conflicts.length ? "<p>Merge details</p>" + list(report.conflicts) : "") +
        (report.duplicate_candidates.length ? "<p>Matched profiles</p>" + list(report.duplicate_candidates.map(
          (p) => "People row " + p.row + " · " + p.name + " · " + p.reason)) : "");
      draft = report.token ? { ...input, token: report.token } : null;
      confirmButton.disabled = !draft;
      $("#import-preview").hidden = false;
    });
  });

  confirmButton.onclick = () => act(async () => {
    if (!draft) return;
    await send("import/confirm", "POST", draft);
    importForm.reset();
    formatChanged();
    await refresh();
    status.textContent = "Import saved.";
  });
  $("#cancel-import").onclick = () => {
    discardPreview();
    importForm.reset();
    formatChanged();
    status.textContent = "Import cancelled.";
  };

  fields.id.onchange = fillProfile;
  profileForm.onsubmit = (event) => {
    event.preventDefault();
    act(async () => {
      const id = fields.id.value;
      const values = Object.fromEntries(["name", "company", "position", "profile_url"].map(
        (key) => [key, fields[key].value]));
      const saved = await send(id ? "profiles/" + id : "profiles", id ? "PUT" : "POST", values);
      await refresh(saved.id);
      status.textContent = "Profile saved.";
    });
  };
  $("#select-owner").onclick = () => act(async () => {
    const id = fields.id.value;
    await send("owner/" + id, "PUT");
    await refresh(id);
    status.textContent = "Account owner updated.";
  });
  $("#delete-profile").onclick = () => act(async () => {
    const id = fields.id.value;
    if (!confirm("Remove this profile and all its relationships?")) return;
    await send("profiles/" + id, "DELETE");
    await refresh();
    status.textContent = "Profile removed.";
  });

  relationshipForm.onsubmit = (event) => {
    event.preventDefault();
    act(async () => {
      await send("relationships", "POST", Object.fromEntries(["source", "target", "strength"].map(
        (key) => [key, Number(relationshipForm.elements[key].value)])));
      await refresh();
      status.textContent = "Relationship added.";
    });
  };
  $("#relationships").onsubmit = (event) => {
    event.preventDefault();
    const form = event.target;
    act(async () => {
      await send("relationships", "PUT", {
        source: Number(form.dataset.source), target: Number(form.dataset.target),
        strength: Number(form.elements.strength.value),
      });
      await refresh();
      status.textContent = "Strength updated.";
    });
  };
  $("#relationships").onclick = (event) => {
    if (!event.target.matches("[data-remove]")) return;
    const form = event.target.closest("form");
    act(async () => {
      if (!confirm("Remove this known relationship?")) return;
      await send("relationships/" + form.dataset.source + "/" + form.dataset.target, "DELETE");
      await refresh();
      status.textContent = "Relationship removed.";
    });
  };
  $("#clear-network").onclick = () => act(async () => {
    if (!confirm("Permanently clear all personal profiles and relationships?")) return;
    await send("network?confirm=clear", "DELETE");
    await refresh();
    status.textContent = "Personal network cleared.";
  });

  await networkReady;
  panel.hidden = false;
  formatChanged();
  await act(() => loadManagement());
}
