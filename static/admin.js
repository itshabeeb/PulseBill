const $ = (selector) => document.querySelector(selector);
let config = { plans: [], tariffs: {}, discount: {} };
let customers = [];
const show = (selector, message) => { const element = $(selector); element.textContent = message || ""; element.hidden = !message; };
const currency = (value) => `₹${Number(value || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;

async function api(url, options = {}) {
  const response = await fetch(url, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

function renderPlans() {
  $("#plans-list").innerHTML = config.plans.map((plan, index) => {
    const tariffs = plan.tariffs || { VOICE: 0, SMS: 0, DATA: 0 };
    return `<div class="plan-block"><div class="plan-row"><input data-plan="name" data-index="${index}" value="${plan.name}" placeholder="Plan name" required><input data-plan="code" data-index="${index}" value="${plan.code}" placeholder="Plan code" required><label class="inline-input">₹<input data-plan="monthly_price" data-index="${index}" type="number" min="0" step="0.01" value="${plan.monthly_price}" required></label><button type="button" class="icon-button remove-plan" data-index="${index}" aria-label="Remove plan">×</button></div><div class="plan-tariffs"><label>Voice / minute (₹)<input data-tariff="VOICE" data-index="${index}" type="number" min="0" step="0.01" value="${tariffs.VOICE}" required></label><label>SMS / message (₹)<input data-tariff="SMS" data-index="${index}" type="number" min="0" step="0.01" value="${tariffs.SMS}" required></label><label>Data / MB (₹)<input data-tariff="DATA" data-index="${index}" type="number" min="0" step="0.001" value="${tariffs.DATA}" required></label></div></div>`;
  }).join("");
  $("#customer-plan").innerHTML = config.plans.map((plan) => `<option value="${plan.code}">${plan.name}</option>`).join("");
}
function renderCustomers() {
  $("#admin-customers").innerHTML = customers.length ? customers.map((customer) => `<tr><td><strong>${customer.name}</strong></td><td>${customer.phone_number}</td><td>${customer.active_plan}</td><td><button class="icon-button delete-customer" data-phone="${encodeURIComponent(customer.phone_number)}">Delete</button></td></tr>`).join("") : '<tr><td colspan="4" class="empty">No customers found.</td></tr>';
  $("#invoice-customer").innerHTML = customers.map((customer) => `<option value="${customer.phone_number}">${customer.name} · ${customer.phone_number}</option>`).join("");
}
function renderAnalytics(data) {
  $("#analytics-revenue").textContent = currency(data.stats.revenue);
  $("#analytics-loss").textContent = currency(data.stats.unpaid_exposure);
  const topPlan = data.analytics.plans[0];
  $("#analytics-plan").textContent = topPlan ? topPlan.plan : "—";
  $("#analytics-overall").textContent = data.analytics.top_overall.customer ? `${data.analytics.top_overall.customer} (${data.analytics.top_overall.usage} records)` : "—";
  $("#plan-trend").innerHTML = data.analytics.plans.length
    ? data.analytics.plans.map((plan, index) => `<div class="trend-row"><div><strong>${index === 0 ? "↗ " : ""}${plan.plan}</strong><small>${plan.customer_count} customer${plan.customer_count === 1 ? "" : "s"} chose this plan · ${plan.usage_count} usage records</small></div><span>${plan.customer_share}%</span></div>`).join("")
    : '<div class="empty">No customer plan choices yet.</div>';
  $("#demand-cards").innerHTML = Object.entries(data.analytics.demand).map(([category, item]) => `<div class="demand-card"><strong>${category}</strong><span>${item.usage_count} usage records · ₹${item.cost.toLocaleString("en-IN")}</span><small>Top customer: ${item.top_customer || "—"} (${item.top_usage} ${category.toLowerCase()} records)</small></div>`).join("");
}
function fillConfig() {
  renderPlans();
  $("#discount-name").value = config.discount.name || ""; $("#discount-percentage").value = config.discount.percentage || 0;
}
async function loadAdmin() {
  try { const data = await api("/api/admin/config"); config = data; const dashboard = await api("/api/dashboard"); customers = dashboard.customers; fillConfig(); renderCustomers(); renderAnalytics(dashboard); $("#login-view").hidden = true; $("#admin-view").hidden = false; }
  catch (error) { if (error.message !== "Admin login required.") show("#login-error", error.message); }
}
$("#login-form").addEventListener("submit", async (event) => { event.preventDefault(); show("#login-error", ""); try { await api("/api/admin/login", { method: "POST", body: JSON.stringify({ password: $("#admin-password").value }) }); loadAdmin(); } catch (error) { show("#login-error", error.message); } });
$("#logout-button").addEventListener("click", async () => { await api("/api/admin/logout", { method: "POST" }); location.reload(); });
$("#add-plan").addEventListener("click", () => { config.plans.push({ name: "New plan", code: `PLAN_${Date.now()}`, monthly_price: 0, tariffs: { VOICE: 0, SMS: 0, DATA: 0 } }); renderPlans(); });
$("#plans-list").addEventListener("click", (event) => { if (event.target.classList.contains("remove-plan")) { config.plans.splice(Number(event.target.dataset.index), 1); renderPlans(); } });
$("#config-form").addEventListener("input", (event) => { const index = Number(event.target.dataset.index); const field = event.target.dataset.plan; const tariff = event.target.dataset.tariff; if (field) config.plans[index][field] = event.target.value; if (tariff) { config.plans[index].tariffs = config.plans[index].tariffs || {}; config.plans[index].tariffs[tariff] = event.target.value; } });
$("#config-form").addEventListener("submit", async (event) => { event.preventDefault(); show("#admin-error", ""); try { config.discount = { name: $("#discount-name").value, percentage: $("#discount-percentage").value }; config = await api("/api/admin/config", { method: "PUT", body: JSON.stringify(config) }); fillConfig(); show("#admin-message", "Billing settings saved."); setTimeout(() => show("#admin-message", ""), 2500); } catch (error) { show("#admin-error", error.message); } });
$("#customer-form").addEventListener("submit", async (event) => { event.preventDefault(); try { const customer = await api("/api/admin/customers", { method: "POST", body: JSON.stringify({ name: $("#customer-name").value, phone_number: $("#customer-phone").value, active_plan: $("#customer-plan").value }) }); customers.unshift(customer); renderCustomers(); event.target.reset(); show("#admin-message", "Customer added."); } catch (error) { show("#admin-error", error.message); } });
$("#admin-customers").addEventListener("click", async (event) => { if (!event.target.classList.contains("delete-customer")) return; if (!confirm("Delete this customer?")) return; try { const phone = decodeURIComponent(event.target.dataset.phone); await api(`/api/admin/customers/${encodeURIComponent(phone)}`, { method: "DELETE" }); customers = customers.filter((customer) => customer.phone_number !== phone); renderCustomers(); } catch (error) { show("#admin-error", error.message); } });
$("#invoice-form").addEventListener("submit", async (event) => { event.preventDefault(); try { const invoice = await api("/api/admin/invoices", { method: "POST", body: JSON.stringify({ phone_number: $("#invoice-customer").value, due_date: `${$("#invoice-due").value}T23:59:59`, disconnect_date: `${$("#invoice-disconnect").value}T23:59:59` }) }); show("#admin-message", `Invoice ${invoice.invoice_id} issued for ${currency(invoice.financials.grand_total)}.`); event.target.reset(); } catch (error) { show("#admin-error", error.message); } });
loadAdmin();
