import unittest

from app import app, calculate_mortgage


DEFAULTS = {
    "home_price": 425000,
    "down_payment_percent": 20,
    "interest_rate": 6.5,
    "term_years": 30,
    "property_tax_yearly": 5100,
    "home_insurance_yearly": 1800,
    "pmi_monthly": 0,
    "hoa_monthly": 0,
    "extra_payment_monthly": 0,
    "closing_cost_percent": 3,
    "gross_income_monthly": 12000,
    "monthly_debts": 500,
}


class MortgageCalculatorTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_zero_interest_payment_and_month_count(self):
        inputs = {**DEFAULTS, "home_price": 120000, "down_payment_percent": 0, "interest_rate": 0, "term_years": 10}
        result = calculate_mortgage(inputs)
        self.assertAlmostEqual(result["principal_interest_monthly"], 1000)
        self.assertEqual(result["payoff_months"], 120)
        self.assertAlmostEqual(result["total_interest_with_extra"], 0)
        self.assertEqual(len(result["annual_schedule"]), 10)

    def test_paid_in_full_loan_has_no_amortization_rows(self):
        result = calculate_mortgage({**DEFAULTS, "down_payment_percent": 100})
        self.assertEqual(result["loan_amount"], 0)
        self.assertEqual(result["payoff_months"], 0)
        self.assertEqual(result["annual_schedule"], [])

    def test_extra_principal_reduces_interest_and_payoff_time(self):
        baseline = calculate_mortgage(DEFAULTS)
        faster = calculate_mortgage({**DEFAULTS, "extra_payment_monthly": 300})
        self.assertGreater(faster["interest_saved"], 0)
        self.assertGreater(faster["months_saved"], 0)
        self.assertLess(faster["total_interest_with_extra"], baseline["total_interest_with_extra"])
        self.assertEqual(len(faster["annual_schedule"]), (faster["payoff_months"] + 11) // 12)

    def test_api_returns_calculation_and_security_headers(self):
        response = self.client.post("/api/calculate", json=DEFAULTS)
        self.assertEqual(response.status_code, 200)
        self.assertIn("monthly_housing_total", response.json)
        self.assertEqual(len(response.json["monthly_schedule"]), 360)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_api_rejects_out_of_range_input(self):
        response = self.client.post("/api/calculate", json={**DEFAULTS, "interest_rate": 101})
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json)

    def test_api_requires_json(self):
        response = self.client.post("/api/calculate", data="home_price=100")
        self.assertEqual(response.status_code, 415)

    def test_api_returns_json_for_malformed_body(self):
        response = self.client.post("/api/calculate", data="{", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json)

    def test_google_indexing_routes_use_configured_site_origin(self):
        original_site_url = app.config["SITE_URL"]
        original_verification = app.config["GOOGLE_SITE_VERIFICATION"]
        self.addCleanup(app.config.update, SITE_URL=original_site_url,
                        GOOGLE_SITE_VERIFICATION=original_verification)
        app.config["SITE_URL"] = "https://haven.example/"
        app.config["GOOGLE_SITE_VERIFICATION"] = "verification-token"

        page = self.client.get("/")
        robots = self.client.get("/robots.txt")
        sitemap = self.client.get("/sitemap.xml")
        favicon = self.client.get("/static/favicon.svg")

        self.assertIn(b'rel="canonical" href="https://haven.example/"', page.data)
        self.assertIn(b'rel="icon"', page.data)
        self.assertIn(b'content="verification-token"', page.data)
        self.assertIn(b"Sitemap: https://haven.example/sitemap.xml", robots.data)
        self.assertIn(b"<loc>https://haven.example/</loc>", sitemap.data)
        self.assertEqual(sitemap.mimetype, "application/xml")
        self.assertEqual(favicon.status_code, 200)
        self.assertEqual(favicon.mimetype, "image/svg+xml")
        favicon.close()

    def test_google_html_file_verification_returns_exact_token(self):
        response = self.client.get("/googleb0606aacb1a6286c.html")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_data(as_text=True),
            "google-site-verification: googleb0606aacb1a6286c.html",
        )

    def test_sitemap_is_not_built_from_an_untrusted_request_host(self):
        original_site_url = app.config["SITE_URL"]
        self.addCleanup(app.config.update, SITE_URL=original_site_url)
        app.config["SITE_URL"] = ""

        response = self.client.get("/sitemap.xml", headers={"Host": "attacker.example"})

        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"attacker.example", response.data)


if __name__ == "__main__":
    unittest.main()
