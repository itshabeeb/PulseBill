# PulseBill telecom billing dashboard

PulseBill is a telecom billing workflow prototype with plan-specific rating, monthly usage estimates, invoice lifecycle simulation, customer self-service, and operational analytics. It is designed as a portfolio/demo project, not as a production payment processor.

## Run locally

1. Keep `MONGODB_URI` and optionally `DB_NAME` in `.env`.
2. Add an admin password and a long random Flask session secret to `.env`:

   ```text
   ADMIN_PASSWORD=choose-a-strong-password
   FLASK_SECRET_KEY=choose-a-long-random-secret
   ```

3. Install dependencies:

   ```powershell
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

4. Generate sample billing data safely:

   ```powershell
   .\venv\Scripts\python.exe billing_project.py
   ```

   By default, existing customers, usage records, and invoices are preserved. To explicitly erase and regenerate those collections, run `billing_project.py --reset` and confirm by typing `RESET`.

5. Start the website:

   ```powershell
   .\venv\Scripts\python.exe app.py
   ```

Open `http://127.0.0.1:5000` in a browser.

## Panels

- `/admin` lets an authenticated administrator manage plans, each plan's tariffs, discounts, and customers.
- `/customer` lets a customer enter their registered phone number and view their current estimate.

Changes made in the admin panel are stored in the `settings` collection and are used by the customer estimate immediately.

## Billing behavior

- Current estimates include only CDR usage in the current calendar-month billing cycle.
- Invoice totals are snapshots of the plan, tariffs, discount, tax, and usage at issue time.
- Only one invoice can be issued per customer for a billing cycle.
- Monetary calculations use decimal arithmetic with two-decimal currency rounding.
- Unpaid invoice totals are reported as **unpaid exposure**, not accounting loss.
- The customer "Pay now" action is a simulation. Integrate a payment provider and verified customer authentication before handling real accounts or money.

## Tests

Run the billing calculation and access-control tests with:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests
```

Set `APP_ENV=production` in deployment and provide a unique `FLASK_SECRET_KEY`. The built-in Flask development server is for local testing only; deploy behind a production WSGI server.
