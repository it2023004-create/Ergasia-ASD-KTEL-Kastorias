"use strict";
const DAYS = ["Δευτέρα", "Τρίτη", "Τετάρτη", "Πέμπτη", "Παρασκευή", "Σάββατο", "Κυριακή"];
const $ = (sel) => document.querySelector(sel);

// Δημιουργία στοιχείων με textContent (ποτέ innerHTML), ώστε να μην εκτελείται κώδικας από δεδομένα
function el(tag, text, attrs = {}) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  for (const key in attrs) node.setAttribute(key, attrs[key]);
  return node;
}

async function api(path, options) {
  try {
    const r = await fetch(path, options);
    const data = await r.json().catch(() => ({}));
    return { ok: r.ok, data };
  } catch {
    return { ok: false, data: { error: "Δεν υπάρχει σύνδεση με τον διακομιστή. Δοκιμάστε ξανά." } };
  }
}

function say(kind, text) {
  const box = $("#msg");
  box.className = "msg " + kind;
  box.textContent = (kind === "error" ? "Σφάλμα: " : "") + text;
}

const daysText = (d) => (d === "1234567" ? "Καθημερινά" : [...d].map((n) => DAYS[n - 1]).join(", "));
const dateText = (iso) => iso.split("-").reverse().join("/");

const pages = {
  search() {
    const form = $("#search"), out = $("#results");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      out.replaceChildren();
      const f = form.elements;
      if (f.from.value === f.to.value) return say("error", "Η αφετηρία και ο προορισμός πρέπει να είναι διαφορετικά.");
      say("info", "Αναζήτηση…");
      const q = new URLSearchParams({ from: f.from.value, to: f.to.value, day: f.day.value });
      const r = await api("/api/departures?" + q);
      if (!r.ok) return say("error", r.data.error);
      if (!r.data.length) return say("info", "Δεν βρέθηκαν δρομολόγια για αυτή την επιλογή.");
      say("ok", `Βρέθηκαν ${r.data.length} δρομολόγια.`);
      const table = el("table");
      table.append(el("caption", `${f.from.value} προς ${f.to.value}`));
      const head = el("tr");
      head.append(el("th", "Ώρα αναχώρησης", { scope: "col" }), el("th", "Ημέρες", { scope: "col" }));
      const thead = el("thead");
      thead.append(head);
      table.append(thead);
      const body = el("tbody");
      for (const d of r.data) {
        const row = el("tr");
        row.append(el("td", d.time, { class: "time" }), el("td", daysText(d.days)));
        body.append(row);
      }
      table.append(body);
      out.append(table);
    });
  },

  async discounts() {
    const r = await api("/api/discounts");
    if (!r.ok) return say("error", r.data.error);
    for (const d of r.data) {
      const s = el("section", undefined, { class: "card" });
      s.append(el("h2", `Έκπτωση ${d.percent}%`), el("p", d.conditions));
      $("#list").append(s);
    }
  },

  cancel() {
    const form = $("#lookup"), box = $("#ticket"), det = $("#details");
    const ask = $("#ask"), cancelBtn = $("#cancel");
    let current = null;

    function showTicket(t) {
      det.replaceChildren();
      const rows = [
        ["Κωδικός", t.code], ["Διαδρομή", `${t.from} προς ${t.to}`],
        ["Ημερομηνία", dateText(t.travel_date)], ["Ώρα αναχώρησης", t.time],
        ["Επιβάτης", t.passenger_name], ["Κατάσταση", t.status === "active" ? "Ενεργό" : "Ακυρωμένο"],
      ];
      for (const [k, v] of rows) det.append(el("dt", k), el("dd", v));
      cancelBtn.hidden = t.status !== "active";
      ask.hidden = true;
      box.hidden = false;
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      box.hidden = true;
      const code = form.elements.code.value.trim();
      const email = form.elements.email.value.trim();
      if (!code) return say("error", "Συμπληρώστε τον κωδικό εισιτηρίου.");
      const r = await api(`/api/tickets/${encodeURIComponent(code)}?email=${encodeURIComponent(email)}`);
      if (!r.ok) return say("error", r.data.error);
      current = { code, email };
      say("info", "Βρέθηκε το εισιτήριο.");
      showTicket(r.data);
    });

    cancelBtn.addEventListener("click", () => { cancelBtn.hidden = true; ask.hidden = false; $("#yes").focus(); });
    $("#no").addEventListener("click", () => { ask.hidden = true; cancelBtn.hidden = false; cancelBtn.focus(); });
    $("#yes").addEventListener("click", async () => {
      const url = `/api/tickets/${encodeURIComponent(current.code)}?email=${encodeURIComponent(current.email)}`;
      const r = await api(url, { method: "DELETE" });
      if (!r.ok) return say("error", r.data.error);
      const info = await api(url);
      if (info.ok) showTicket(info.data);
      say("ok", "Το εισιτήριο ακυρώθηκε. Η επιστροφή χρημάτων δεν υποστηρίζεται σε αυτή την εκπαιδευτική έκδοση.");
    });
  },
};

pages[document.body.dataset.page]?.();