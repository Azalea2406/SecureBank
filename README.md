# SecureBank: banking demo with fraud detection
FastAPI, SQLite, scikit-learn, pytest, Docker, GitHub Actions. Demo only, with synthetic data and fake money.

## Run
    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    ADMIN_PASSWORD=choose-one uvicorn app.main:app --reload
Windows PowerShell: `$env:ADMIN_PASSWORD="choose-one"; uvicorn app.main:app --reload`

Open http://127.0.0.1:8000 (API docs at /docs). Test with `python -m pytest`.

## Try it
Create two users, send 500, then send 90000 to see how large transfers are scored. Log in as `admin` to see flagged ones.

## How fraud scoring works
A RandomForest trained at startup on synthetic data, using amount, hour (IST), new payee and transfers in the last hour.
Flagged transfers still go through and are listed for review.

## Limitations
No HTTPS or rate limiting of its own, and the model is not validated on real data. Not for production.
