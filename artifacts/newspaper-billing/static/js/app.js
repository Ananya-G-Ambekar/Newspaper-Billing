(() => {
  const $ = (id) => document.getElementById(id);

  const state = {
    editingId: null,
    selectedCustomerId: null,
    selectedBillIds: new Set(),
    lastBills: [],
  };

  const fmt = (n) => `₹${Number(n || 0).toFixed(2)}`;

  function toast(msg) {
    let el = document.querySelector(".toast");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("show"), 2200);
  }

  // ---------------------------------------------------------------------
  // Dashboard
  // ---------------------------------------------------------------------
  async function loadDashboard() {
    const res = await fetch("/billing-api/dashboard");
    const data = await res.json();
    $("stat-today").textContent = fmt(data.todays_collection);
    $("stat-pending").textContent = fmt(data.pending_balance);
    $("stat-customers").textContent = data.total_customers;
    $("stat-bills").textContent = data.total_bills;
    $("stat-month").textContent = fmt(data.monthly_collection);
  }

  // ---------------------------------------------------------------------
  // Calculation
  // ---------------------------------------------------------------------
  function recalc() {
    const amount = parseFloat($("newspaper-amount").value) || 0;
    const old = parseFloat($("old-balance").value) || 0;
    const paid = parseFloat($("amount-paid").value) || 0;
    const total = old + amount;
    const balance = total - paid;
    $("calc-total").textContent = fmt(total);
    $("calc-balance").textContent = fmt(balance);
  }

  ["newspaper-amount", "old-balance", "amount-paid"].forEach((id) =>
    $(id).addEventListener("input", recalc)
  );

  // ---------------------------------------------------------------------
  // Customer search / autofill
  // ---------------------------------------------------------------------
  let searchTimer = null;
  $("customer-name").addEventListener("input", () => {
    state.selectedCustomerId = null;
    $("customer-id").value = "";
    const q = $("customer-name").value.trim();
    clearTimeout(searchTimer);
    if (!q) {
      $("customer-suggestions").classList.remove("open");
      return;
    }
    searchTimer = setTimeout(async () => {
      const res = await fetch(`/billing-api/customers/search?q=${encodeURIComponent(q)}`);
      const customers = await res.json();
      renderSuggestions(customers);
    }, 200);
  });

  function renderSuggestions(customers) {
    const box = $("customer-suggestions");
    if (!customers.length) {
      box.classList.remove("open");
      box.innerHTML = "";
      return;
    }
    box.innerHTML = customers
      .map(
        (c) => `
        <div class="suggestion-item" data-id="${c.id}">
          ${c.name}
          <small>${c.phone || "-"} &middot; ${c.village || "-"}</small>
        </div>`
      )
      .join("");
    box.classList.add("open");
    box.querySelectorAll(".suggestion-item").forEach((item) => {
      item.addEventListener("click", () => selectCustomer(Number(item.dataset.id)));
    });
  }

  async function selectCustomer(id) {
    $("customer-suggestions").classList.remove("open");
    const res = await fetch(`/billing-api/customers/${id}/history`);
    if (!res.ok) return;
    const data = await res.json();
    state.selectedCustomerId = id;
    $("customer-id").value = id;
    $("customer-name").value = data.customer.name;
    $("phone").value = data.customer.phone || "";
    $("village").value = data.customer.village || "";
    $("old-balance").value = data.previous_balance || 0;
    recalc();
    renderHistory(data);
  }

  function renderHistory(data) {
    const box = $("history-box");
    const content = $("history-content");
    if (!data.bills.length) {
      box.hidden = true;
      content.innerHTML = "";
      return;
    }
    box.hidden = false;
    content.innerHTML = `
      <p>ಈ ಹಿಂದಿನ ಬಾಕಿ / Previous Balance: <strong>${fmt(data.previous_balance)}</strong></p>
      <table class="history-table">
        <thead>
          <tr><th>ರಶೀದಿ</th><th>ದಿನಾಂಕ</th><th>ತಿಂಗಳು</th><th>ಒಟ್ಟು</th><th>ಪಾವತಿ</th><th>ಬಾಕಿ</th></tr>
        </thead>
        <tbody>
          ${data.bills
            .slice(0, 8)
            .map(
              (b) => `
              <tr>
                <td>${b.receipt_no}</td>
                <td>${b.bill_date}</td>
                <td>${b.month}</td>
                <td>${fmt(b.total)}</td>
                <td>${fmt(b.amount_paid)}</td>
                <td>${fmt(b.balance)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".field--search")) {
      $("customer-suggestions").classList.remove("open");
    }
  });

  // ---------------------------------------------------------------------
  // Bill form save / reset / delete
  // ---------------------------------------------------------------------
  $("bill-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      customer_id: $("customer-id").value || null,
      customer_name: $("customer-name").value.trim(),
      phone: $("phone").value.trim(),
      village: $("village").value.trim(),
      bill_date: $("bill-date").value,
      month: $("month").value,
      newspaper_amount: parseFloat($("newspaper-amount").value) || 0,
      old_balance: parseFloat($("old-balance").value) || 0,
      amount_paid: parseFloat($("amount-paid").value) || 0,
      notes: $("notes").value.trim(),
    };

    const isUpdate = Boolean(state.editingId);
    const url = isUpdate ? `/billing-api/bills/${state.editingId}` : "/billing-api/bills";
    const res = await fetch(url, {
      method: isUpdate ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      toast("ದೋಷ / Error saving bill");
      return;
    }
    const bill = await res.json();
    toast(isUpdate ? "ಬಿಲ್ ಅಪ್‌ಡೇಟ್ ಆಗಿದೆ" : `ಬಿಲ್ ಉಳಿಸಲಾಗಿದೆ: ${bill.receipt_no}`);
    resetForm();
    loadDashboard();
    loadBills();
  });

  function resetForm() {
    state.editingId = null;
    state.selectedCustomerId = null;
    $("bill-id").value = "";
    $("customer-id").value = "";
    $("bill-form").reset();
    $("bill-date").value = new Date().toISOString().slice(0, 10);
    $("history-box").hidden = true;
    $("form-title").textContent = "ಹೊಸ ಬಿಲ್ / New Bill";
    $("delete-btn").hidden = true;
    recalc();
  }

  $("reset-btn").addEventListener("click", resetForm);

  $("delete-btn").addEventListener("click", async () => {
    if (!state.editingId) return;
    if (!confirm("ಈ ಬಿಲ್ ಅಳಿಸಬೇಕೆ? / Delete this bill?")) return;
    await fetch(`/billing-api/bills/${state.editingId}`, { method: "DELETE" });
    toast("ಬಿಲ್ ಅಳಿಸಲಾಗಿದೆ / Bill deleted");
    resetForm();
    loadDashboard();
    loadBills();
  });

  async function editBill(id) {
    const res = await fetch(`/billing-api/bills/${id}`);
    if (!res.ok) return;
    const b = await res.json();
    state.editingId = b.id;
    $("bill-id").value = b.id;
    $("customer-id").value = b.customer_id;
    $("customer-name").value = b.customer_name;
    $("phone").value = b.phone || "";
    $("village").value = b.village || "";
    $("bill-date").value = b.bill_date;
    $("month").value = b.month;
    $("newspaper-amount").value = b.newspaper_amount;
    $("old-balance").value = b.old_balance;
    $("amount-paid").value = b.amount_paid;
    $("notes").value = b.notes || "";
    $("form-title").textContent = `ಬಿಲ್ ಸಂಪಾದನೆ / Edit Bill — ${b.receipt_no}`;
    $("delete-btn").hidden = false;
    recalc();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // ---------------------------------------------------------------------
  // Bills table / search / bulk print
  // ---------------------------------------------------------------------
  async function loadBills() {
    const search = $("search-input").value.trim();
    const month = $("search-month").value;
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (month) params.set("month", month);
    const res = await fetch(`/billing-api/bills?${params.toString()}`);
    const bills = await res.json();
    state.lastBills = bills;
    renderBillsTable(bills);
  }

  function renderBillsTable(bills) {
    const tbody = $("bills-tbody");
    if (!bills.length) {
      tbody.innerHTML = `<tr><td colspan="10" style="text-align:center;color:#8a7a5c;padding:20px;">ಬಿಲ್‌ಗಳು ಸಿಗಲಿಲ್ಲ / No bills found</td></tr>`;
      updateBulkCount();
      return;
    }
    tbody.innerHTML = bills
      .map((b) => {
        const balClass =
          b.balance > 0 ? "balance-positive" : "balance-zero";
        const checked = state.selectedBillIds.has(b.id) ? "checked" : "";
        return `
        <tr>
          <td><input type="checkbox" class="row-check" data-id="${b.id}" ${checked} /></td>
          <td>${b.receipt_no}</td>
          <td>${b.bill_date}</td>
          <td>${b.customer_name}</td>
          <td>${b.village || "-"}</td>
          <td>${b.month}</td>
          <td>${fmt(b.total)}</td>
          <td>${fmt(b.amount_paid)}</td>
          <td class="${balClass}">${fmt(b.balance)}</td>
          <td>
            <div class="row-actions">
              <button data-action="edit" data-id="${b.id}">✎ Edit</button>
              <button data-action="print" data-id="${b.id}">🖨 Print</button>
              <button data-action="pdf" data-id="${b.id}">⬇ PDF</button>
            </div>
          </td>
        </tr>`;
      })
      .join("");

    tbody.querySelectorAll(".row-check").forEach((cb) => {
      cb.addEventListener("change", () => {
        const id = Number(cb.dataset.id);
        if (cb.checked) state.selectedBillIds.add(id);
        else state.selectedBillIds.delete(id);
        updateBulkCount();
      });
    });

    tbody.querySelectorAll("button[data-action]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = Number(btn.dataset.id);
        const action = btn.dataset.action;
        if (action === "edit") editBill(id);
        if (action === "print") window.open(`/receipt/${id}`, "_blank");
        if (action === "pdf") window.open(`/receipt/${id}/pdf`, "_blank");
      });
    });
    updateBulkCount();
  }

  function updateBulkCount() {
    $("bulk-count").textContent = `${state.selectedBillIds.size} selected`;
  }

  $("select-all-btn").addEventListener("click", () => {
    const allSelected = state.lastBills.every((b) => state.selectedBillIds.has(b.id));
    if (allSelected) {
      state.selectedBillIds.clear();
    } else {
      state.lastBills.forEach((b) => state.selectedBillIds.add(b.id));
    }
    renderBillsTable(state.lastBills);
  });

  $("print6-btn").addEventListener("click", () => {
    const ids = Array.from(state.selectedBillIds);
    if (!ids.length) {
      toast("ದಯವಿಟ್ಟು ಬಿಲ್‌ಗಳನ್ನು ಆಯ್ಕೆಮಾಡಿ / Select bills first");
      return;
    }
    window.open(`/print6?ids=${ids.join(",")}`, "_blank");
  });

  $("pdf6-btn").addEventListener("click", () => {
    const ids = Array.from(state.selectedBillIds);
    if (!ids.length) {
      toast("ದಯವಿಟ್ಟು ಬಿಲ್‌ಗಳನ್ನು ಆಯ್ಕೆಮಾಡಿ / Select bills first");
      return;
    }
    window.open(`/print6/pdf?ids=${ids.join(",")}`, "_blank");
  });

  $("search-btn").addEventListener("click", loadBills);
  $("search-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") loadBills();
  });
  $("search-month").addEventListener("change", loadBills);

  // ---------------------------------------------------------------------
  // Backup / restore
  // ---------------------------------------------------------------------
  $("backup-btn").addEventListener("click", () => {
    window.open("/billing-api/backup", "_blank");
  });

  $("restore-input").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    if (!confirm("ಪ್ರಸ್ತುತ ಡೇಟಾ ಬದಲಿಯಾಗುತ್ತದೆ. ಮುಂದುವರಿಸಬೇಕೆ? / This will overwrite current data. Continue?")) {
      e.target.value = "";
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    await fetch("/billing-api/restore", { method: "POST", body: formData });
    toast("ಡೇಟಾಬೇಸ್ ಪುನಃಸ್ಥಾಪಿಸಲಾಗಿದೆ / Database restored");
    e.target.value = "";
    loadDashboard();
    loadBills();
  });

  // ---------------------------------------------------------------------
  // Init
  // ---------------------------------------------------------------------
  $("month").value = new Date().toISOString().slice(0, 7);
  recalc();
  loadDashboard();
  loadBills();
})();
