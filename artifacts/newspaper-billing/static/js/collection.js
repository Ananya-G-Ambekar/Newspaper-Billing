(function () {
  const searchInput = document.getElementById("collection-search");
  const monthInput = document.getElementById("collection-month");
  const monthClearBtn = document.getElementById("collection-month-clear");
  const sortSelect = document.getElementById("collection-sort");
  const statusEl = document.getElementById("collection-status");
  const tbody = document.getElementById("collection-tbody");
  const totalCustomersEl = document.getElementById("collection-total-customers");
  const totalBalanceEl = document.getElementById("collection-total-balance");
  const totalPaidEl = document.getElementById("collection-total-paid");

  const printBtn = document.getElementById("print-btn");
  const csvBtn = document.getElementById("csv-btn");
  const xlsxBtn = document.getElementById("xlsx-btn");
  const pdfBtn = document.getElementById("pdf-btn");

  const AUTO_REFRESH_MS = 15000;
  let refreshTimer = null;
  let inFlightController = null;

  function money(v) {
    return "₹" + Number(v || 0).toFixed(2);
  }

  function buildParams() {
    const params = new URLSearchParams();
    const search = searchInput.value.trim();
    const month = monthInput.value.trim();
    const sort = sortSelect.value;
    if (search) params.set("search", search);
    if (month) params.set("month", month);
    params.set("sort", sort);
    return params;
  }

  function renderRows(rows) {
    if (!rows.length) {
      tbody.innerHTML =
        '<tr><td colspan="7" class="empty-row">ಯಾವುದೇ ಬಿಲ್‌ಗಳು ಕಂಡುಬಂದಿಲ್ಲ / No bills found.</td></tr>';
      return;
    }
    tbody.innerHTML = rows
      .map(
        (b) => `
        <tr>
          <td>${b.serial_no}</td>
          <td>${escapeHtml(b.customer_name)}</td>
          <td>${escapeHtml(b.phone || "-")}</td>
          <td>${escapeHtml(b.month_label || b.month)}</td>
          <td>${money(b.total)}</td>
          <td>${money(b.amount_paid)}</td>
          <td>
            <div class="row-actions">
              <button type="button" data-action="view" data-id="${b.id}">View</button>
              <button type="button" data-action="print" data-id="${b.id}">Print</button>
            </div>
          </td>
        </tr>`
      )
      .join("");
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function load(showLoading) {
    if (showLoading) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-row">Loading...</td></tr>';
    }
    if (inFlightController) {
      inFlightController.abort();
    }
    inFlightController = new AbortController();
    try {
      const res = await fetch(`/billing-api/collection-list?${buildParams().toString()}`, {
        signal: inFlightController.signal,
      });
      if (!res.ok) throw new Error("Failed to load collection list");
      const data = await res.json();
      renderRows(data.rows);
      totalCustomersEl.textContent = `Total Customers: ${data.totals.total_customers}`;
      totalBalanceEl.textContent = money(data.totals.total_balance);
      totalPaidEl.textContent = money(data.totals.total_paid);
      const now = new Date();
      statusEl.textContent = `Updated ${now.toLocaleTimeString()}`;
    } catch (err) {
      if (err.name !== "AbortError") {
        statusEl.textContent = "Failed to update";
      }
    }
  }

  function scheduleAutoRefresh() {
    if (refreshTimer) clearInterval(refreshTimer);
    refreshTimer = setInterval(() => load(false), AUTO_REFRESH_MS);
  }

  searchInput.addEventListener("input", debounce(() => load(false), 300));
  monthInput.addEventListener("change", () => load(true));
  sortSelect.addEventListener("change", () => load(true));
  monthClearBtn.addEventListener("click", () => {
    monthInput.value = "";
    load(true);
  });

  function debounce(fn, delay) {
    let t;
    return (...args) => {
      clearTimeout(t);
      t = setTimeout(() => fn(...args), delay);
    };
  }

  tbody.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-action]");
    if (!btn) return;
    const id = btn.dataset.id;
    if (btn.dataset.action === "view") {
      window.open(`/receipt/${id}`, "_blank");
    } else if (btn.dataset.action === "print") {
      window.open(`/receipt/${id}`, "_blank");
    }
  });

  printBtn.addEventListener("click", () => {
    window.open(`/collection-list/print?${buildParams().toString()}`, "_blank");
  });

  csvBtn.addEventListener("click", () => {
    window.open(`/billing-api/collection-list/csv?${buildParams().toString()}`, "_blank");
  });

  xlsxBtn.addEventListener("click", () => {
    window.open(`/billing-api/collection-list/xlsx?${buildParams().toString()}`, "_blank");
  });

  pdfBtn.addEventListener("click", () => {
    window.open(`/billing-api/collection-list/pdf?${buildParams().toString()}`, "_blank");
  });

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      load(false);
    }
  });

  load(true);
  scheduleAutoRefresh();
})();
