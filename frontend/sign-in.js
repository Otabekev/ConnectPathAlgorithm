"use strict";

for (const id of ["login", "register"]) {
  const form = document.getElementById(id);
  const status = document.getElementById("account-status");
  document.getElementById(id + "-tab").onclick = () => {
    for (const other of ["login", "register"]) {
      document.getElementById(other).hidden = other !== id;
      document.getElementById(other + "-tab").setAttribute("aria-pressed", String(other === id));
    }
    status.textContent = "";
  };
  form.onsubmit = async (event) => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    status.textContent = "";
    try {
      const response = await fetch("/personal/api/account/" + id, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      if (!response.ok) {
        const { detail } = await response.json();
        throw new Error(Array.isArray(detail) ? detail.map((item) => item.msg).join(". ") : detail);
      }
      location.replace("/personal");
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
  };
}
