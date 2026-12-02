import unittest
from datetime import datetime

from app import app, calculate_estimate, current_billing_period


class BillingCalculationTests(unittest.TestCase):
    def test_estimate_uses_decimal_rounding_and_plan_tariffs(self):
        customer = {"active_plan": "PLAN_STANDARD"}
        usage = [
            {"_id": "VOICE", "duration_seconds": 61, "count": 1},
            {"_id": "SMS", "duration_seconds": 0, "count": 2},
            {"_id": "DATA", "duration_seconds": 0, "data_volume_mb": 10},
        ]
        config = {
            "plans": [
                {
                    "code": "PLAN_STANDARD",
                    "monthly_price": 100,
                    "tariffs": {"VOICE": 1.5, "SMS": 0.5, "DATA": 0.05},
                }
            ],
            "discount": {"name": "Loyalty", "percentage": 10},
        }

        estimate = calculate_estimate(customer, usage, config)

        self.assertEqual(estimate["usage_charges"], 3.03)
        self.assertEqual(estimate["discount"], 10.3)
        self.assertEqual(estimate["tax"], 16.69)
        self.assertEqual(estimate["grand_total"], 109.42)

    def test_current_billing_period_starts_first_of_month(self):
        start, end = current_billing_period(datetime(2026, 11, 29, 21, 0))

        self.assertEqual(start, datetime(2026, 11, 1))
        self.assertEqual(end, datetime(2026, 11, 29, 21, 0))

    def test_admin_api_requires_authenticated_session(self):
        with app.test_client() as client:
            response = client.get("/api/admin/config")

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
