import argparse
import os
import random
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv                                  
from pymongo import MongoClient

parser = argparse.ArgumentParser(description="Create demo telecom billing data.")
parser.add_argument(
    "--reset",
    action="store_true",
    help="Delete existing customers, CDRs, and invoices before creating demo data.",
)
args = parser.parse_args()

load_dotenv(Path(__file__).with_name(".env"))
MONGO_URI = os.getenv("MONGODB_URI")
DB_NAME = os.getenv("DB_NAME", "telecom_billing")

if not MONGO_URI:
    raise ValueError("MONGO_URI missing from .env file!")

client = MongoClient(MONGO_URI)
db = client[DB_NAME]

print("Connected to MongoDB successfully!")

if args.reset:
    confirmation = input("This deletes all customers, CDRs, and invoices. Type RESET to continue: ")
    if confirmation != "RESET":
        raise SystemExit("Reset cancelled.")
    db.customers.drop()
    db.cdrs.drop()
    db.invoices.drop()

# Add demo customers only when their phone numbers are not already present.
sample_customers = [
    {
        "phone_number": "+919876543210",
        "name": "Alex Mercer",
        "account_type": "postpaid",
        "active_plan": "PLAN_5G_UNLIMITED",
        "created_at": datetime.now()
    },
    {
        "phone_number": "+919123456789",
        "name": "Rahul Sharma",
        "account_type": "postpaid",
        "active_plan": "PLAN_SUPER_SAVER",
        "created_at": datetime.now()
    }
]
for customer in sample_customers:
    db.customers.update_one(
        {"phone_number": customer["phone_number"]},
        {"$setOnInsert": customer},
        upsert=True,
    )
print("Demo customers ensured.")

if db.cdrs.count_documents({}) == 0:
    phone_pool = ["+919876543210", "+919123456789", "+919988776655", "+919443322110"]
    services = ["VOICE", "SMS", "DATA"]
    cdrs = []

    for _ in range(100):
        caller = random.choice(phone_pool[:2])
        receiver = random.choice(phone_pool)
        service = random.choice(services)
        duration = random.randint(15, 1200) if service == "VOICE" else 0
        data_mb = random.randint(100, 3000) if service == "DATA" else 0

        if service == "VOICE":
            cost = round((duration / 60) * 1.5, 2)
        elif service == "DATA":
            cost = round(data_mb * 0.05, 2)
        else:
            cost = 0.50

        cdrs.append({
            "caller_number": caller,
            "receiver_number": receiver,
            "service_type": service,
            "duration_seconds": duration,
            "data_volume_mb": data_mb,
            "cost": cost,
            "timestamp": datetime.now() - timedelta(days=random.randint(0, 25))
        })

    db.cdrs.insert_many(cdrs)
    print("100 demo CDR records generated and inserted.")
else:
    print("CDRs already exist; skipping sample usage generation.")

target_phone = "+919876543210"

pipeline = [
    {"$match": {"caller_number": target_phone}},
    {
        "$group": {
            "_id": "$caller_number",
            "total_voice_seconds": {
                "$sum": {"$cond": [{"$eq": ["$service_type", "VOICE"]}, "$duration_seconds", 0]}
            },
            "total_sms_count": {
                "$sum": {"$cond": [{"$eq": ["$service_type", "SMS"]}, 1, 0]}
            },
            "total_data_mb": {
                "$sum": {"$cond": [{"$eq": ["$service_type", "DATA"]}, "$data_volume_mb", 0]}
            },
            "usage_cost": {"$sum": "$cost"}
        }
    }
]

summary_list = list(db.cdrs.aggregate(pipeline))

if summary_list and not db.invoices.find_one({"phone_number": target_phone}):
    summary = summary_list[0]
    customer = db.customers.find_one({"phone_number": target_phone}) or {}
    billing_config = db.settings.find_one({"_id": "billing_config"}) or {}
    active_plan = next(
        (
            plan for plan in billing_config.get("plans", [])
            if plan.get("code") == customer.get("active_plan")
        ),
        {},
    )
    base_plan_rate = float(active_plan.get("monthly_price", 299.00))
    usage_total = round(summary["usage_cost"], 2)
    subtotal = base_plan_rate + usage_total
    tax = round(subtotal * 0.18, 2)
    grand_total = round(subtotal + tax, 2)

    invoice_doc = {
        "invoice_id": f"INV-{datetime.now():%Y%m}-{random.randint(1000, 9999)}",
        "phone_number": target_phone,
        "customer_name": "Alex Mercer",
        "usage_summary": {
            "voice_mins": summary["total_voice_seconds"] // 60,
            "sms_count": summary["total_sms_count"],
            "data_gb": round(summary["total_data_mb"] / 1024, 2)
        },
        "financials": {
            "base_plan": base_plan_rate,
            "usage_charges": usage_total,
            "subtotal": subtotal,
            "tax_18_percent": tax,
            "grand_total": grand_total,
            "currency": "INR"
        },
        "status": "UNPAID",
        "generated_at": datetime.now(),
        "issued_at": datetime.now(),
        "billing_period_start": datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0),
        "billing_period_end": datetime.now(),
    }

    db.invoices.insert_one(invoice_doc)
    print(f"Invoice generated for {target_phone}!")
    print(f"Grand Total: ₹{grand_total}")
elif db.invoices.find_one({"phone_number": target_phone}):
    print(f"An invoice already exists for {target_phone}; skipping invoice generation.")