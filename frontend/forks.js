"use strict";

const forkPost = (path, value = {}) => api("/api/" + path, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(value),
});

async function showMembership(id, card) {
  const membership = await api("/api/membership/" + id);
  if (selected !== id) return;
  const section = document.createElement("div");
  section.className = "fork-link";
  const label = document.createElement("span");
  label.textContent = membership.linked ? "ConnectPath member" :
    membership.registered ? "ConnectPath account match. Confirm the association." : "Not registered on ConnectPath";
  section.append(label);
  if (membership.status) {
    const status = document.createElement("span");
    status.className = "fork-state";
    status.dataset.status = membership.status;
    status.textContent = membership.status + " fork";
    section.append(status);
  }
  if (membership.linked && !["pending", "approved"].includes(membership.status)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "primary";
    button.textContent = "Request Network Fork";
    button.onclick = async () => {
      button.disabled = true;
      try {
        await forkPost("forks/profile/" + id);
        if (selected === id) await showProfile(id);
      } catch (error) {
        toast(error.message);
        button.disabled = false;
      }
    };
    section.append(button);
  } else if (membership.registered && !membership.linked) {
    const form = document.createElement("form");
    form.className = "fork-link";
    form.innerHTML = '<label>Code from this member <input name="code" maxlength="100" required></label>' +
      '<button class="secondary">Confirm account link</button>';
    form.onsubmit = async (event) => {
      event.preventDefault();
      try {
        await forkPost("membership/" + id, { code: form.elements.code.value });
        if (selected === id) await showProfile(id);
      } catch (error) { toast(error.message); }
    };
    section.append(form);
  }
  card.append(section);
}

async function setupAccountNavigation() {
  let page = "network";
  let tab = "incoming";
  let request = 0;
  let revision;
  let checking = false;
  const nav = $("#account-nav");
  const panel = $("#account-panel");
  const content = $("#account-content");
  const status = $("#fork-status");
  const myNetwork = $("#personal-panel");
  const layout = $("main.layout");
  const account = await api("/api/account");
  nav.hidden = false;
  $("#network-mode").hidden = true;
  $("#network-account").textContent = account.name;
  const refreshDashboard = await personalDashboardReady;
  revision = (await api("/api/revision")).revision;

  async function refreshNetwork() {
    if (checking || !$("#import-preview").hidden || $("#personal-controls").inert) return;
    checking = true;
    try {
      const next = (await api("/api/revision")).revision;
      if (next !== revision && page === "network" && $("#import-preview").hidden &&
          !$("#personal-controls").inert) {
        await refreshDashboard();
        revision = next;
      }
    } finally {
      checking = false;
    }
  }

  const timestamp = (value) => value ? new Date(value.replace(" ", "T") + "Z").toLocaleString() : "Pending";

  function action(handler) {
    return async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      status.textContent = "";
      try { await handler(button); }
      catch (error) { status.textContent = error.message; }
      finally { button.disabled = false; }
    };
  }

  async function show(next) {
    const id = ++request;
    page = next;
    status.textContent = "";
    for (const button of nav.querySelectorAll("[data-page]")) {
      if (button.dataset.page === next) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    }
    myNetwork.hidden = layout.hidden = next !== "network";
    panel.hidden = next === "network";
    if (next === "network") {
      await refreshNetwork();
      return;
    }
    $("#account-heading").textContent = { forks: "Fork Requests", contributors: "Contributors", account: "Account" }[next];
    content.replaceChildren();
    if (next === "account") {
      content.innerHTML = '<p>' + esc(account.name) + ' &middot; ' + esc(account.email) + '</p>' +
        '<p>Self-reported LinkedIn profile &middot; ' + esc(account.linkedin_url) + '</p>' +
        '<label>Account confirmation code <input readonly value="' + esc(account.link_code) + '"></label>' +
        '<p class="hint">Share this code directly with people who should link your profile to your ConnectPath account. ' +
        'You approve each fork request separately.</p>';
      return;
    }
    const [items, imports] = await Promise.all([
      api(next === "forks" ? "/api/forks" : "/api/contributors"),
      next === "contributors" ? api("/api/manual-contributors") : [],
    ]);
    if (id !== request) return;
    if (next === "forks") {
      const tabs = document.createElement("div");
      tabs.className = "tabs";
      tabs.setAttribute("role", "tablist");
      tabs.innerHTML = ["incoming", "sent"].map((key) =>
        '<button type="button" role="tab" data-side="' + key + '" aria-selected="' + (tab === key) + '">' +
          (key === "incoming" ? "Incoming requests" : "Sent requests") + '</button>').join("");
      tabs.onclick = (event) => {
        if (event.target.dataset.side) { tab = event.target.dataset.side; show("forks").catch((e) => toast(e.message)); }
      };
      content.append(tabs);
    }
    const rows = next === "forks" ? items[tab] : items;
    const list = document.createElement("ul");
    list.className = "fork-list";
    for (const item of rows) {
      const row = document.createElement("li");
      row.innerHTML = '<strong>' + esc(item.name) + '</strong><p><a href="' +
        esc(item.linkedin_url) + '" target="_blank" rel="noopener noreferrer">LinkedIn profile</a></p>';
      if (next === "contributors") {
        row.innerHTML += '<p>' + esc(item.sync_status) + ' &middot; ' + (item.connection_count ?? 0) +
          ' shared connections &middot; Last sync ' + esc(timestamp(item.synced_at)) + '</p>' +
          '<button class="secondary" data-act="sync">Sync Network</button> ' +
          '<button class="ghost" data-act="hub"' + (item.hub_id ? "" : " disabled") + '>View Hub</button> ' +
          '<button class="secondary" data-act="remove">Remove Fork</button>';
        row.querySelector('[data-act="remove"]').onclick = action(async () => {
          if (!confirm("Remove this fork from your network? You can send a new request later.")) return;
          await forkPost("contributors/" + item.id + "/remove");
          await show("contributors");
          status.textContent = "Fork removed. Send a new request from Fork Requests → Sent requests.";
        });
        row.querySelector('[data-act="sync"]').onclick = action(async () => {
          await forkPost("contributors/" + item.id + "/sync");
          await show("contributors");
        });
        row.querySelector('[data-act="hub"]').onclick = action(async () => {
          await show("network");
          await showProfile(item.hub_id, { expandFork: true });
          $("#graph").scrollIntoView({ block: "center" });
        });
      } else {
        row.innerHTML += '<p class="fork-state" data-status="' + item.status + '">' + item.status + '</p><p>' +
          esc(timestamp(item.created_at)) + ' &middot; ' + esc(item.scope) + '</p>';
        if (tab === "incoming" && item.status === "approved") {
          row.innerHTML += '<p>Revoking removes the data shared through this fork from the requester’s network.</p>' +
            '<button class="secondary" type="button" data-act="revoke">Revoke access</button>';
          row.querySelector('[data-act="revoke"]').onclick = action(async () => {
            if (!confirm("Revoke this requester’s access to your shared contacts?")) return;
            await forkPost("forks/" + item.id + "/revoke");
            await show("forks");
          });
        }
        if (tab === "sent" && item.status === "removed") {
          const again = document.createElement("button");
          again.className = "primary";
          again.type = "button";
          again.textContent = "Request Again";
          again.onclick = action(async () => {
            await forkPost("forks/" + item.id + "/request-again");
            await show("forks");
          });
          row.append(again);
        }
        if (item.revoked_at) {
          const revokedAt = document.createElement("p");
          revokedAt.textContent = (item.status === "removed" ? "Fork removed " : "Access revoked ") + timestamp(item.revoked_at);
          row.append(revokedAt);
        }
        if (tab === "incoming" && item.status === "pending") {
          row.innerHTML += '<p>Approval shares a copy of eligible contacts from the exports you marked shareable.</p>' +
            '<label class="label-toggle"><input type="checkbox"> I am authorized to share these contacts</label> ' +
            '<button class="primary" data-decision="approved">Approve</button> ' +
            '<button class="secondary" data-decision="declined">Decline</button>';
          for (const button of row.querySelectorAll("[data-decision]")) {
            button.onclick = action(async () => {
              await forkPost("forks/" + item.id + "/decision", {
                status: button.dataset.decision, authorized: row.querySelector("input").checked,
              });
              await show("forks");
            });
          }
        }
      }
      list.append(row);
    }
    if (rows.length) content.append(list);
    else content.append(document.createTextNode(next === "forks" ? "No requests yet." : "No approved contributors yet."));
    if (next === "contributors" && imports.length) {
      const heading = document.createElement("h3");
      heading.textContent = "Manual contributor imports";
      content.append(heading);
      const manual = document.createElement("ul");
      manual.className = "fork-list";
      for (const item of imports) {
        const row = document.createElement("li");
        row.innerHTML = '<strong>' + esc(item.name) + '</strong><p>' + esc(item.dataset) +
          ' &middot; ' + item.connection_count + ' imported connections</p>' +
          '<button class="secondary" type="button">Remove Import</button>';
        row.querySelector("button").onclick = action(async () => {
          if (!confirm("Remove this contributor import from your network?")) return;
          await forkPost("manual-contributors/" + item.hub_id + "/remove", { dataset: item.dataset });
          await show("contributors");
          status.textContent = "Contributor import removed.";
        });
        manual.append(row);
      }
      content.append(manual);
    }
  }

  for (const button of nav.querySelectorAll("[data-page]")) {
    button.onclick = action(() => show(button.dataset.page));
  }
  $("#logout").onclick = action(async () => {
    await forkPost("account/logout");
    location.replace("/personal/sign-in");
  });
  setInterval(() => {
    if (!document.hidden && page === "network") refreshNetwork().catch((error) => toast(error.message));
  }, 5000);
  window.addEventListener("focus", async () => {
    if (page === "account") return;
    try {
      if (page === "network") await refreshNetwork();
      else await show(page);
    } catch (error) { toast(error.message); }
  });
}

if (personalMode) networkReady.then(setupAccountNavigation).catch((error) => toast(error.message));
