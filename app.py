"""Flask application for mortgage estimates and amortization schedules."""

from __future__ import annotations

import logging
import math
import os
from typing import Any
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from flask import Flask, Response, jsonify, render_template, request


app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=16 * 1024,
    JSON_SORT_KEYS=False,
    SITE_URL=os.environ.get(
        "SITE_URL", "https://haven-mortgage-planner.wasmer.app"
    ).strip().rstrip("/"),
    GOOGLE_SITE_VERIFICATION=os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip(),
)

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger(__name__)

GOOGLE_VERIFICATION_FILE = "googleb0606aacb1a6286c.html"

FIELD_LIMITS = {
    "home_price": (1, 100_000_000),
    "down_payment_percent": (0, 100),
    "interest_rate": (0, 30),
    "term_years": (1, 50),
    "property_tax_yearly": (0, 1_000_000),
    "home_insurance_yearly": (0, 1_000_000),
    "pmi_monthly": (0, 50_000),
    "hoa_monthly": (0, 50_000),
    "extra_payment_monthly": (0, 100_000),
    "closing_cost_percent": (0, 20),
    "gross_income_monthly": (0, 10_000_000),
    "monthly_debts": (0, 10_000_000),
}


class InputError(ValueError):
    """Raised when a calculator input is invalid."""


def _validated_inputs(payload: Any) -> dict[str, float]:
    if not isinstance(payload, dict):
        raise InputError("Send calculator inputs as a JSON object.")

    values: dict[str, float] = {}
    for field, (minimum, maximum) in FIELD_LIMITS.items():
        raw_value = payload.get(field)
        if isinstance(raw_value, bool):
            raise InputError(f"{field.replace('_', ' ').capitalize()} must be a number.")
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            raise InputError(f"{field.replace('_', ' ').capitalize()} must be a number.") from None
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise InputError(
                f"{field.replace('_', ' ').capitalize()} must be between "
                f"{minimum:,.0f} and {maximum:,.0f}."
            )
        values[field] = value
    return values


def _monthly_payment(principal: float, monthly_rate: float, months: int) -> float:
    if principal <= 0:
        return 0.0
    if monthly_rate == 0:
        return principal / months
    return principal * monthly_rate / (1 - (1 + monthly_rate) ** -months)


def _amortize(principal: float, monthly_rate: float, scheduled_payment: float,
              extra_payment: float, months: int) -> dict[str, Any]:
    if principal <= 0:
        return {
            "total_interest": 0.0,
            "payoff_months": 0,
            "annual_schedule": [],
            "monthly_schedule": [],
        }

    balance = principal
    total_interest = 0.0
    annual: list[dict[str, float | int]] = []
    current_year = {"year": 1, "principal": 0.0, "interest": 0.0, "ending_balance": balance}
    payoff_month = 0
    monthly_rows: list[dict[str, float | int]] = []

    for month in range(1, months + 1):
        interest = balance * monthly_rate
        principal_paid = min(balance, max(0.0, scheduled_payment - interest) + extra_payment)
        actual_payment = interest + principal_paid
        balance = max(0.0, balance - principal_paid)
        total_interest += interest
        current_year["principal"] += principal_paid
        current_year["interest"] += interest
        current_year["ending_balance"] = balance
        monthly_rows.append({
            "month": month,
            "payment": actual_payment,
            "principal": principal_paid,
            "interest": interest,
            "balance": balance,
        })
        if balance <= 0.005:
            payoff_month = month
            annual.append(current_year)
            break
        if month % 12 == 0 or month == months:
            annual.append(current_year)
            current_year = {
                "year": month // 12 + 1,
                "principal": 0.0,
                "interest": 0.0,
                "ending_balance": balance,
            }

    if payoff_month == 0:
        payoff_month = months
        annual.append(current_year)
    return {
        "total_interest": total_interest,
        "payoff_months": payoff_month,
        "annual_schedule": annual,
        "monthly_schedule": monthly_rows,
    }


def _max_affordable_price(inputs: dict[str, float], monthly_income: float,
                          monthly_debts: float) -> float | None:
    if monthly_income <= 0:
        return None

    housing_budget = min(monthly_income * 0.28, monthly_income * 0.36 - monthly_debts)
    if housing_budget <= inputs["hoa_monthly"] + inputs["pmi_monthly"]:
        return 0.0

    monthly_rate = inputs["interest_rate"] / 1200
    months = int(inputs["term_years"] * 12)
    down_factor = 1 - inputs["down_payment_percent"] / 100
    tax_rate = inputs["property_tax_yearly"] / 12 / inputs["home_price"]
    insurance_rate = inputs["home_insurance_yearly"] / 12 / inputs["home_price"]

    def monthly_housing(price: float) -> float:
        loan_payment = _monthly_payment(price * down_factor, monthly_rate, months)
        return (
            loan_payment
            + price * (tax_rate + insurance_rate)
            + inputs["hoa_monthly"]
            + inputs["pmi_monthly"]
        )

    low, high = 0.0, 100_000_000.0
    for _ in range(64):
        middle = (low + high) / 2
        if monthly_housing(middle) <= housing_budget:
            low = middle
        else:
            high = middle
    return low


def calculate_mortgage(inputs: dict[str, float]) -> dict[str, Any]:
    """Calculate mortgage costs, affordability, and repayment schedules."""
    home_price = inputs["home_price"]
    down_payment = home_price * inputs["down_payment_percent"] / 100
    loan_amount = home_price - down_payment
    months = int(inputs["term_years"] * 12)
    monthly_rate = inputs["interest_rate"] / 1200
    principal_interest = _monthly_payment(loan_amount, monthly_rate, months)
    taxes = inputs["property_tax_yearly"] / 12
    insurance = inputs["home_insurance_yearly"] / 12
    monthly_housing = (
        principal_interest + taxes + insurance + inputs["pmi_monthly"] + inputs["hoa_monthly"]
    )
    closing_costs = home_price * inputs["closing_cost_percent"] / 100

    baseline = _amortize(loan_amount, monthly_rate, principal_interest, 0, months)
    accelerated = _amortize(
        loan_amount, monthly_rate, principal_interest, inputs["extra_payment_monthly"], months
    )
    income = inputs["gross_income_monthly"]
    debts = inputs["monthly_debts"]
    front_dti = monthly_housing / income * 100 if income else None
    back_dti = (monthly_housing + debts) / income * 100 if income else None

    return {
        "home_price": home_price,
        "down_payment": down_payment,
        "loan_amount": loan_amount,
        "loan_to_value_percent": loan_amount / home_price * 100,
        "principal_interest_monthly": principal_interest,
        "property_tax_monthly": taxes,
        "home_insurance_monthly": insurance,
        "pmi_monthly": inputs["pmi_monthly"],
        "hoa_monthly": inputs["hoa_monthly"],
        "monthly_housing_total": monthly_housing,
        "cash_to_close": down_payment + closing_costs,
        "closing_costs": closing_costs,
        "total_paid_without_extra": loan_amount + baseline["total_interest"],
        "total_interest_without_extra": baseline["total_interest"],
        "total_interest_with_extra": accelerated["total_interest"],
        "interest_saved": max(0.0, baseline["total_interest"] - accelerated["total_interest"]),
        "months_saved": max(0, baseline["payoff_months"] - accelerated["payoff_months"]),
        "payoff_months": accelerated["payoff_months"],
        "payoff_years": accelerated["payoff_months"] / 12,
        "front_end_dti_percent": front_dti,
        "back_end_dti_percent": back_dti,
        "estimated_max_home_price": _max_affordable_price(inputs, income, debts),
        "annual_schedule": accelerated["annual_schedule"],
        "monthly_schedule": accelerated["monthly_schedule"],
    }


def _configured_site_url() -> str | None:
    site_url = app.config["SITE_URL"]
    if not site_url:
        return None

    parsed_url = urlsplit(site_url)
    if (
        parsed_url.scheme not in {"http", "https"}
        or not parsed_url.netloc
        or parsed_url.path not in {"", "/"}
        or parsed_url.query
        or parsed_url.fragment
        or parsed_url.username
        or parsed_url.password
    ):
        logger.error("SITE_URL must be an absolute HTTP(S) origin without a path, query, or fragment.")
        return None
    return f"{parsed_url.scheme}://{parsed_url.netloc}"


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; "
        "img-src 'self' data:; connect-src 'self'; base-uri 'self'; "
        "form-action 'self'; frame-ancestors 'none'"
    )
    return response


@app.get("/")
def index():
    site_url = _configured_site_url()
    return render_template(
        "index.html",
        canonical_url=f"{site_url}/" if site_url else None,
        google_site_verification=app.config["GOOGLE_SITE_VERIFICATION"],
    )


@app.get(f"/{GOOGLE_VERIFICATION_FILE}")
def google_site_verification_file():
    return Response(
        f"google-site-verification: {GOOGLE_VERIFICATION_FILE}",
        mimetype="text/html",
    )


@app.get("/robots.txt")
def robots_txt():
    lines = ["User-agent: *", "Allow: /", "Disallow: /api/"]
    site_url = _configured_site_url()
    if site_url:
        lines.append(f"Sitemap: {site_url}/sitemap.xml")
    return Response("\n".join(lines) + "\n", mimetype="text/plain")


@app.get("/sitemap.xml")
def sitemap():
    site_url = _configured_site_url()
    if not site_url:
        return Response(
            "Set SITE_URL to the deployed site origin to enable the sitemap.\n",
            status=503,
            mimetype="text/plain",
        )

    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{escape(site_url)}/</loc></url>"
        "</urlset>"
    )
    return Response(sitemap_xml, mimetype="application/xml")


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/api/calculate")
def api_calculate():
    if not request.is_json:
        return jsonify({"error": "Content-Type must be application/json."}), 415
    try:
        payload = request.get_json(silent=True)
        if payload is None:
            raise InputError("Request body must contain valid JSON.")
        inputs = _validated_inputs(payload)
        return jsonify(calculate_mortgage(inputs))
    except InputError as error:
        return jsonify({"error": str(error)}), 400
    except Exception:
        logger.exception("Mortgage calculation failed")
        return jsonify({"error": "The calculation could not be completed. Please try again."}), 500


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
