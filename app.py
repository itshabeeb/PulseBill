import os
import uuid
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from pymongo import MongoClient
from pymongo.errors import PyMongoError

load_dotenv(Path(__file__).with_name(".env"))

app = Flask(__name__)
app_environment = os.getenv("APP_ENV", "development").lower()
session_secret = os.getenv("FLASK_SECRET_KEY")
if app_environment == "production" and (
    not session_secret or session_secret in {"your-long-random-secret", "local-development-key"}
):
    raise RuntimeError("Set a unique FLASK_SECRET_KEY before running in production.")
app.secret_key = session_secret or "local-development-key"
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=app_environment == "production",
)
mongo_uri = os.getenv("MONGODB_URI")
db_name = os.getenv("DB_NAME", "telecom_billing")
mongo_client = None


def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def current_billing_period(now=None):
    now = now or datetime.now()
    return datetime(now.year, now.month, 1), now

DEFAULT_CONFIG = {
    "plans": [
        {"code": "PLAN_5G_UNLIMITED", "name": "5G Unlimited", "monthly_price": 799, "tariffs": {"VOICE": 1.5, "SMS": 0.5, "DATA": 0.05}},
        {"code": "PLAN_SUPER_SAVER", "name": "Super Saver", "monthly_price": 299, "tariffs": {"VOICE": 1.5, "SMS": 0.5, "DATA": 0.05}},
    ],
    "discount": {"name": "Welcome discount", "percentage": 0},
}


def get_database():
    global mongo_client
    if not mongo_uri:
        raise RuntimeError("MONGODB_URI is missing. Add it to the .env file.")
    if mongo_client is None:
        mongo_client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
    mongo_client.admin.command("ping")
    return mongo_client[db_name]


def serialize(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, list):
        return [serialize(item) for item in value]
    if isinstance(value, dict):
        return {key: serialize(item) for key, item in value.items() if key != "_id"}
    return value


def get_config(db):
    config = db.settings.find_one({"_id": "billing_config"}) or {}
    plans = config.get("plans", DEFAULT_CONFIG["plans"])
    for plan in plans:
        plan.setdefault("tariffs", {"VOICE": 1.5, "SMS": 0.5, "DATA": 0.05})
    return {
        "plans": plans,
        "discount": config.get("discount", DEFAULT_CONFIG["discount"]),
    }


def admin_required(route):
    @wraps(route)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return jsonify({"error": "Admin login required."}), 401
        return route(*args, **kwargs)

    return wrapped


def get_usage(db, phone_number, period_start=None, period_end=None):
    match = {"caller_number": phone_number}
    if period_start is not None and period_end is not None:
        match["timestamp"] = {"$gte": period_start, "$lte": period_end}
    return list(
        db.cdrs.aggregate(
            [
                {"$match": match},
                {
                    "$group": {
                        "_id": "$service_type",
                        "count": {"$sum": 1},
                        "duration_seconds": {"$sum": "$duration_seconds"},
                        "data_volume_mb": {"$sum": "$data_volume_mb"},
                    }
                },
            ]
        )
    )


def calculate_estimate(customer, usage, config):
    plan = next(
        (item for item in config["plans"] if item["code"] == customer.get("active_plan")),
        {"monthly_price": 0, "tariffs": {}},
    )
    tariffs = plan.get("tariffs", {})
    usage_total = Decimal("0")
    usage_summary = {"voice_minutes": 0, "sms_count": 0, "data_mb": 0}
    for item in usage:
        service = item["_id"]
        if service == "VOICE":
            usage_summary["voice_minutes"] = round(item.get("duration_seconds", 0) / 60, 1)
            usage_total += Decimal(str(item.get("duration_seconds", 0))) / Decimal("60") * Decimal(str(tariffs.get("VOICE", 0)))
        elif service == "SMS":
            usage_summary["sms_count"] = item.get("count", 0)
            usage_total += Decimal(str(item.get("count", 0))) * Decimal(str(tariffs.get("SMS", 0)))
        elif service == "DATA":
            usage_summary["data_mb"] = item.get("data_volume_mb", 0)
            usage_total += Decimal(str(item.get("data_volume_mb", 0))) * Decimal(str(tariffs.get("DATA", 0)))
    plan_price = money(plan.get("monthly_price", 0))
    usage_total = money(usage_total)
    subtotal = money(plan_price + usage_total)
    discount_rate = Decimal(str(config["discount"].get("percentage", 0)))
    discount = money(subtotal * discount_rate / Decimal("100"))
    taxable = money(subtotal - discount)
    tax = money(taxable * Decimal("0.18"))
    return {
        "plan_price": float(plan_price),
        "usage_charges": float(usage_total),
        "subtotal": float(subtotal),
        "discount": float(discount),
        "discount_name": config["discount"].get("name", ""),
        "tax": float(tax),
        "grand_total": float(money(taxable + tax)),
        "usage_summary": usage_summary,
    }


def get_dashboard_data():
    db = get_database()
    customers = list(db.customers.find({}, {"_id": 0}).sort("created_at", -1))
    invoices = list(db.invoices.find({}, {"_id": 0}).sort("generated_at", -1).limit(10))
    usage = [
        {
            "service_type": row["_id"],
            "count": row["count"],
            "cost": row["cost"],
        }
        for row in db.cdrs.aggregate(
            [{"$group": {"_id": "$service_type", "count": {"$sum": 1}, "cost": {"$sum": "$cost"}}}]
        )
    ]
    all_invoices = list(db.invoices.find({}, {"_id": 0}))
    paid_revenue = sum(invoice.get("financials", {}).get("grand_total", 0) for invoice in all_invoices if invoice.get("status") == "PAID")
    unpaid_exposure = sum(invoice.get("financials", {}).get("grand_total", 0) for invoice in all_invoices if invoice.get("status") != "PAID")
    customer_records = list(db.customers.find({}, {"_id": 0, "phone_number": 1, "name": 1, "active_plan": 1}))
    customer_plans = {customer["phone_number"]: customer.get("active_plan", "Unknown") for customer in customer_records}
    customer_names = {customer["phone_number"]: customer.get("name", customer["phone_number"]) for customer in customer_records}
    demand = {}
    for service in ("VOICE", "SMS", "DATA"):
        rows = list(db.cdrs.aggregate([
            {"$match": {"service_type": service}},
            {"$group": {"_id": "$caller_number", "count": {"$sum": 1}, "value": {"$sum": "$cost"}}},
            {"$sort": {"count": -1}},
        ]))
        demand[service] = {
            "usage_count": sum(row["count"] for row in rows),
            "cost": round(sum(row["value"] for row in rows), 2),
            "top_customer": customer_names.get(rows[0]["_id"], rows[0]["_id"]) if rows else None,
            "top_customer_phone": rows[0]["_id"] if rows else None,
            "top_usage": rows[0]["count"] if rows else 0,
        }
    plan_usage = {}
    plan_customers = {}
    overall_usage = {}
    for customer in customer_records:
        plan = customer.get("active_plan", "Unknown")
        plan_customers[plan] = plan_customers.get(plan, 0) + 1
    for row in db.cdrs.find({}, {"_id": 0, "caller_number": 1, "service_type": 1}):
        plan = customer_plans.get(row.get("caller_number"), "Unknown")
        plan_usage[plan] = plan_usage.get(plan, 0) + 1
        caller = row.get("caller_number")
        overall_usage[caller] = overall_usage.get(caller, 0) + 1
    plan_demand = [
        {
            "plan": plan,
            "customer_count": count,
            "customer_share": round((count / len(customers)) * 100, 1) if customers else 0,
            "usage_count": plan_usage.get(plan, 0),
        }
        for plan, count in sorted(plan_customers.items(), key=lambda item: item[1], reverse=True)
    ]
    top_overall = max(overall_usage.items(), key=lambda item: item[1]) if overall_usage else (None, 0)
    return serialize(
        {
            "customers": customers,
            "invoices": invoices,
            "usage": usage,
            "stats": {
                "customers": len(customers),
                "invoices": len(invoices),
                "unpaid": sum(1 for invoice in invoices if invoice.get("status") == "UNPAID"),
                "revenue": round(paid_revenue, 2),
                "unpaid_exposure": round(unpaid_exposure, 2),
            },
            "analytics": {
                "demand": demand,
                "plans": plan_demand,
                "top_overall": {
                    "customer": customer_names.get(top_overall[0], top_overall[0]),
                    "phone": top_overall[0],
                    "usage": top_overall[1],
                },
            },
        }
    )


@app.get("/")
def dashboard():
    return render_template("index.html")


@app.get("/admin")
def admin_page():
    return render_template("admin.html")


@app.get("/customer")
def customer_page():
    return render_template("customer.html")


@app.get("/api/dashboard")
def dashboard_api():
    try:
        return jsonify(get_dashboard_data())
    except (RuntimeError, PyMongoError) as error:
        return jsonify({"error": str(error)}), 503


@app.post("/api/admin/login")
def admin_login():
    configured_password = os.getenv("ADMIN_PASSWORD")
    password = request.json.get("password", "") if request.is_json else ""
    if not configured_password:
        return jsonify({"error": "Set ADMIN_PASSWORD in .env before signing in."}), 503
    if password != configured_password:
        return jsonify({"error": "Invalid admin password."}), 401
    session["admin"] = True
    return jsonify({"ok": True})


@app.post("/api/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return jsonify({"ok": True})


@app.get("/api/admin/config")
@admin_required
def admin_config():
    try:
        return jsonify(serialize(get_config(get_database())))
    except (RuntimeError, PyMongoError) as error:
        return jsonify({"error": str(error)}), 503


@app.put("/api/admin/config")
@admin_required
def update_admin_config():
    payload = request.get_json(silent=True) or {}
    try:
        plans = payload.get("plans", [])
        discount = payload.get("discount", {})
        if not plans or any(not item.get("code") or float(item.get("monthly_price", -1)) < 0 for item in plans):
            raise ValueError("Add at least one plan with a valid non-negative monthly price.")
        percentage = float(discount.get("percentage", 0))
        if not 0 <= percentage <= 100:
            raise ValueError("Discount must be between 0 and 100 percent.")
        config = {
            "plans": [
                {
                    "code": str(item["code"]).strip(),
                    "name": str(item.get("name", item["code"])).strip(),
                    "monthly_price": round(float(item["monthly_price"]), 2),
                    "tariffs": {
                        key: round(float(item.get("tariffs", {}).get(key, -1)), 4)
                        for key in ("VOICE", "SMS", "DATA")
                    },
                }
                for item in plans
            ],
            "discount": {
                "name": str(discount.get("name", "")).strip(),
                "percentage": round(percentage, 2),
            },
        }
        if any(rate < 0 for plan in config["plans"] for rate in plan["tariffs"].values()):
            raise ValueError("Tariffs must be non-negative for every plan.")
        get_database().settings.replace_one({"_id": "billing_config"}, {"_id": "billing_config", **config}, upsert=True)
        return jsonify(config)
    except (ValueError, TypeError) as error:
        return jsonify({"error": str(error)}), 400
    except (RuntimeError, PyMongoError) as error:
        return jsonify({"error": str(error)}), 503


@app.post("/api/admin/invoices")
@admin_required
def issue_invoice():
    payload = request.get_json(silent=True) or {}
    phone = str(payload.get("phone_number", "")).strip()
    try:
        db = get_database()
        customer = db.customers.find_one({"phone_number": phone}, {"_id": 0})
        if not customer:
            return jsonify({"error": "Customer not found."}), 404
        period_start, period_end = current_billing_period()
        if db.invoices.find_one({"phone_number": phone, "billing_period_start": period_start}):
            return jsonify({"error": "An invoice has already been issued for this customer and billing period."}), 409
        due_date = datetime.fromisoformat(str(payload["due_date"]))
        disconnect_date = datetime.fromisoformat(str(payload["disconnect_date"]))
        if due_date.date() < datetime.now().date():
            return jsonify({"error": "Due date must be today or later."}), 400
        if disconnect_date < due_date:
            return jsonify({"error": "Disconnection date must be on or after the due date."}), 400
        config = get_config(db)
        plan = next((item for item in config["plans"] if item["code"] == customer.get("active_plan")), None)
        if plan is None:
            return jsonify({"error": "Customer is assigned to a plan that no longer exists."}), 409
        estimate = calculate_estimate(customer, get_usage(db, phone, period_start, period_end), config)
        issued_at = datetime.now()
        invoice = {
            "invoice_id": f"INV-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}",
            "phone_number": phone,
            "customer_name": customer["name"],
            "plan_code": customer["active_plan"],
            "billing_period_start": period_start,
            "billing_period_end": period_end,
            "tariff_snapshot": plan.get("tariffs", {}),
            "discount_snapshot": config["discount"],
            "financials": {
                "base_plan": estimate["plan_price"],
                "usage_charges": estimate["usage_charges"],
                "subtotal": estimate["subtotal"],
                "discount": estimate["discount"],
                "tax_18_percent": estimate["tax"],
                "grand_total": estimate["grand_total"],
                "currency": "INR",
            },
            "usage_summary": estimate["usage_summary"],
            "status": "UNPAID",
            "issued_at": issued_at,
            "generated_at": issued_at,
            "due_date": due_date,
            "disconnection_date": disconnect_date,
            "reestablished_at": None,
        }
        db.invoices.insert_one(invoice)
        return jsonify(serialize(invoice)), 201
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Customer, due date, and disconnection date are required."}), 400
    except (RuntimeError, PyMongoError) as error:
        return jsonify({"error": str(error)}), 503


@app.post("/api/admin/customers")
@admin_required
def add_customer():
    payload = request.get_json(silent=True) or {}
    phone = str(payload.get("phone_number", "")).strip()
    name = str(payload.get("name", "")).strip()
    plan = str(payload.get("active_plan", "")).strip()
    if not phone or not name or not plan:
        return jsonify({"error": "Name, phone number, and plan are required."}), 400
    try:
        db = get_database()
        if not any(item["code"] == plan for item in get_config(db)["plans"]):
            return jsonify({"error": "Choose a valid active plan."}), 400
        if db.customers.find_one({"phone_number": phone}):
            return jsonify({"error": "A customer with that phone number already exists."}), 409
        customer = {
            "phone_number": phone,
            "name": name,
            "account_type": "postpaid",
            "active_plan": plan,
            "created_at": datetime.now(),
        }
        db.customers.insert_one(customer)
        return jsonify(serialize(customer)), 201
    except (RuntimeError, PyMongoError) as error:
        return jsonify({"error": str(error)}), 503


@app.delete("/api/admin/customers/<path:phone_number>")
@admin_required
def delete_customer(phone_number):
    try:
        result = get_database().customers.delete_one({"phone_number": phone_number})
        if not result.deleted_count:
            return jsonify({"error": "Customer not found."}), 404
        return jsonify({"ok": True})
    except (RuntimeError, PyMongoError) as error:
        return jsonify({"error": str(error)}), 503


@app.post("/api/customer/<path:phone_number>/invoices/<invoice_id>/pay")
def pay_invoice(phone_number, invoice_id):
    try:
        db = get_database()
        invoice = db.invoices.find_one({"invoice_id": invoice_id, "phone_number": phone_number})
        if not invoice:
            return jsonify({"error": "Invoice not found."}), 404
        if invoice.get("status") == "PAID":
            return jsonify(serialize(invoice))
        paid_at = datetime.now()
        db.invoices.update_one(
            {"invoice_id": invoice_id},
            {"$set": {"status": "PAID", "paid_at": paid_at, "reestablished_at": paid_at}},
        )
        return jsonify({"ok": True, "paid_at": paid_at.isoformat(), "reestablished_at": paid_at.isoformat()})
    except (RuntimeError, PyMongoError) as error:
        return jsonify({"error": str(error)}), 503


@app.get("/api/customer/<path:phone_number>")
def customer_details(phone_number):
    try:
        db = get_database()
        customer = db.customers.find_one({"phone_number": phone_number}, {"_id": 0})
        if not customer:
            return jsonify({"error": "Customer not found."}), 404
        config = get_config(db)
        period_start, period_end = current_billing_period()
        usage = get_usage(db, phone_number, period_start, period_end)
        invoices = list(db.invoices.find({"phone_number": phone_number}, {"_id": 0}).sort("issued_at", -1).limit(10))
        return jsonify(
            serialize(
                {
                    "customer": customer,
                    "config": config,
                    "usage": usage,
                    "invoices": invoices,
                    "billing_period": {"start": period_start, "end": period_end},
                    "estimate": calculate_estimate(customer, usage, config),
                }
            )
        )
    except (RuntimeError, PyMongoError) as error:
        return jsonify({"error": str(error)}), 503


if __name__ == "__main__":
    production = app_environment == "production"
    app.run(
        debug=not production and os.getenv("FLASK_DEBUG") == "1",
        host="0.0.0.0" if production else "127.0.0.1",
        port=int(os.getenv("PORT", "5000")),
    )
