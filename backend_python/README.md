# Personal Finance Advisor Agent Backend (Python)

## Tech Stack
- FastAPI
- Per-user JSON files are canonical product persistence (legacy Mongo-backed code remains isolated from product routes)
- Pydantic
- JWT Authentication (PyJWT)
- Bcrypt for password hashing
- Clean architecture
- Environment variables (.env)

## Project Structure
```
backend_python/
  main.py
  .env
  app/
    api/
      __init__.py
      auth.py
      finance.py
      analysis.py
      system.py
    core/
      app.py
      config.py
    models/
      user.py
      finance.py
    schemas/
      user.py
      finance.py
    services/
      user_service.py
      finance_service.py
      analysis_service.py
    utils/
      password.py
      jwt.py
      auth.py
    middleware/
      error_handler.py
```

## Endpoints
- `POST /auth/register` — Register
- `POST /auth/login` — Login
- `POST /finance/income` — Add income
- `POST /finance/expense` — Add expense
- `POST /finance/budget` — Set budget
- `POST /finance/debt` — Add debt
- `GET /analysis/monthly-summary?month=YYYY-MM` — Monthly summary
- `GET /system/disclaimer` — Disclaimer

## How to Run
1. Install dependencies: `pip install -r requirements.txt`
2. For local development, copy `.env.example` to `.env` if you need a persistent JWT signing key or SMTP delivery. Email verification and password reset require SMTP configuration; without it, registered accounts remain unverified. Production requires `ENV=production` and a strong `JWT_SECRET`.
3. Start server: `python run.py`
4. API will be available at `http://localhost:8000`
5. View API documentation at `http://localhost:8000/docs`

## Features
- User registration and authentication with JWT
- Financial data management (income, expenses, budgets, debts)
- Monthly analysis and explainable rule-based recommendations
- RESTful API with automatic documentation
- Atomic JSON file persistence with process-local write locks
- Comprehensive error handling
- Password security with bcrypt

---
This system provides educational financial suggestions and does not replace professional financial advice.
