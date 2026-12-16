# Haven mortgage planner

A responsive Flask mortgage calculator with payment breakdowns, estimated cash-to-close, debt-to-income ratios, an affordability estimate, accelerated-payoff comparison, and downloadable amortization schedule.

Choose from available ISO 4217 currencies (including INR/Indian rupee, EUR/euro, GBP/pound, JPY/yen, and currencies used around the world). Currency selection changes the displayed symbols, formatting, and CSV labels only; it does not convert values or fetch exchange rates. Enter all amounts in the selected currency.

## Run locally

Requires Python 3.10 or later.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. To use a different local port, set `PORT` before starting the app.

## Production

Use a production WSGI server rather than Flask's development server. Waitress is included and works on Windows:

```powershell
waitress-serve --host=0.0.0.0 --port=8000 app:app
```

Set `HOST` and `PORT` for local startup as needed. Place the service behind HTTPS termination and an appropriately configured reverse proxy for public deployment.

## Docker

With Docker Engine and the Compose plugin installed, build and start the container:

```powershell
docker compose up --build -d
```

Open <http://localhost:8000>. Check container health with `docker compose ps` and view logs with `docker compose logs -f`. Stop it with `docker compose down`.

The image uses Waitress, runs as a non-root user, and includes a `/health` check. The Compose service also uses a read-only root filesystem and drops Linux capabilities.

## Tests

```powershell
python -m unittest discover -s tests -v
```

## Estimate assumptions

Payments use standard fixed-rate monthly amortization. Taxes and insurance are monthly averages, while PMI and HOA are treated as constant user-entered costs. Closing costs are estimated as a percentage of the purchase price. Affordability uses illustrative 28% housing and 36% total debt-to-income guidelines; lender requirements differ. Estimates are educational and are not an offer or financial advice.
