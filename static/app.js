const formatCurrency = (value) => `₹${Number(value || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

function renderDashboard(data) {
  document.querySelector("#revenue").textContent = formatCurrency(data.stats.revenue);
  document.querySelector("#customers-count").textContent = data.stats.customers;
  document.querySelector("#invoices-count").textContent = data.stats.invoices;
  document.querySelector("#unpaid-count").textContent = data.stats.unpaid;

  const usage = data.usage;
  const max = Math.max(...usage.map((item) => item.count), 1);
  document.querySelector("#usage-chart").innerHTML = usage.length
    ? usage.map((item) => `<div class="bar" style="height:${Math.max(14, (item.count / max) * 100)}%"><span>${item.service_type}</span></div>`).join("")
    : '<div class="empty">No usage records found.</div>';
  document.querySelector("#usage-legend").innerHTML = usage.map((item) => `<span><i style="background:#6857e8"></i>${item.service_type} · ${item.count}</span>`).join("");

  document.querySelector("#invoice-rows").innerHTML = data.invoices.length
    ? data.invoices.map((invoice) => {
        const financials = invoice.financials || {};
        const status = (invoice.status || "UNKNOWN").toLowerCase();
        return `<tr><td><strong>${invoice.invoice_id || "—"}</strong><small>${invoice.phone_number || ""}</small></td><td>${invoice.customer_name || "—"}</td><td>${invoice.phone_number ? "Telecom plan" : "—"}</td><td><strong>${formatCurrency(financials.grand_total)}</strong></td><td><span class="badge ${status}">${status}</span></td></tr>`;
      }).join("")
    : '<tr><td colspan="5" class="empty">No invoices found. Run billing_project.py to seed data.</td></tr>';

  document.querySelector("#customer-cards").innerHTML = data.customers.length
    ? data.customers.map((customer) => `<div class="customer"><strong>${customer.name || "Unnamed customer"}</strong><span>${customer.phone_number || "No phone"} · ${customer.active_plan || "No active plan"}</span></div>`).join("")
    : '<div class="empty">No customers found.</div>';
}

async function loadDashboard() {
  const error = document.querySelector("#error");
  error.hidden = true;
  try {
    const response = await fetch("/api/dashboard");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unable to load billing data.");
    renderDashboard(data);
  } catch (loadError) {
    error.textContent = `Could not connect to billing data: ${loadError.message}`;
    error.hidden = false;
  }
}

document.querySelector("#refresh-button").addEventListener("click", loadDashboard);
loadDashboard();
