const money = (value) => `₹${Number(value || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
$("#customer-search").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = $("#customer-error"); error.hidden = true;
  try {
    const response = await fetch(`/api/customer/${encodeURIComponent($("#lookup-phone").value.trim())}`);
    const data = await response.json(); if (!response.ok) throw new Error(data.error || "Unable to load account.");
    const estimate = data.estimate; const usage = estimate.usage_summary;
    $("#billing-period").textContent = `Estimate for ${date(data.billing_period.start)} through ${date(data.billing_period.end)}. Issued invoices retain their original price snapshots.`;
    $("#customer-name").textContent = `Welcome, ${data.customer.name}`;
    $("#customer-phone").textContent = data.customer.phone_number;
    $("#customer-plan").textContent = data.customer.active_plan;
    $("#estimate-total").textContent = money(estimate.grand_total); $("#estimate-plan").textContent = money(estimate.plan_price); $("#estimate-usage").textContent = money(estimate.usage_charges);
    $("#discount-note").textContent = estimate.discount ? `${estimate.discount_name}: -${money(estimate.discount)}` : "No discount applied";
    $("#voice-usage").textContent = usage.voice_minutes; $("#sms-usage").textContent = usage.sms_count; $("#data-usage").textContent = usage.data_mb.toLocaleString("en-IN");
    $("#bill-breakdown").innerHTML = `<div class="breakdown-row"><span>Plan</span><strong>${money(estimate.plan_price)}</strong></div><div class="breakdown-row"><span>Usage</span><strong>${money(estimate.usage_charges)}</strong></div><div class="breakdown-row discount-row"><span>${estimate.discount_name || "Discount"}</span><strong>-${money(estimate.discount)}</strong></div><div class="breakdown-row"><span>Tax (18%)</span><strong>${money(estimate.tax)}</strong></div><div class="breakdown-row total-row"><span>Estimated total</span><strong>${money(estimate.grand_total)}</strong></div>`;
    const disconnected = data.invoices.some((invoice) => invoice.status !== "PAID" && invoice.disconnection_date && new Date(invoice.disconnection_date) <= new Date());
    $("#connection-status").textContent = disconnected ? "Connection disconnected" : "Connection active";
    $("#customer-invoices").innerHTML = data.invoices.length ? data.invoices.map((invoice) => `<tr><td><strong>${invoice.invoice_id}</strong></td><td>${date(invoice.due_date)}</td><td>${date(invoice.disconnection_date)}</td><td>${money(invoice.financials.grand_total)}</td><td><span class="badge ${(invoice.status || "").toLowerCase()}">${invoice.status}</span></td><td>${invoice.status === "PAID" ? `<small>Reestablished ${date(invoice.reestablished_at)}</small>` : `<button class="primary-button pay-button" data-invoice="${invoice.invoice_id}">Pay now</button>`}</td></tr>`).join("") : '<tr><td colspan="6" class="empty">No invoices issued yet.</td></tr>';
    $("#customer-result").hidden = false;
  } catch (loadError) { error.textContent = loadError.message; error.hidden = false; }
});
function date(value) { return value ? new Date(value).toLocaleDateString("en-IN") : "—"; }
$("#customer-invoices").addEventListener("click", async (event) => {
  if (!event.target.classList.contains("pay-button")) return;
  const phone = $("#customer-phone").textContent;
  try {
    const response = await fetch(`/api/customer/${encodeURIComponent(phone)}/invoices/${encodeURIComponent(event.target.dataset.invoice)}/pay`, { method: "POST" });
    const data = await response.json(); if (!response.ok) throw new Error(data.error || "Payment failed.");
    document.querySelector("#customer-search").dispatchEvent(new Event("submit", { cancelable: true }));
  } catch (error) { const banner = $("#customer-error"); banner.textContent = error.message; banner.hidden = false; }
});
function $(selector) { return document.querySelector(selector); }
