# DineSphere – AI-Powered Smart Restaurant Reservation Platform

DineSphere is a responsive Flask reservation application with live SQLite availability, CSRF
protection, rate limiting, secure session cookies, password hashing, and an AI dining concierge.

## Stack
- Flask and Gunicorn
- SQLite with WAL mode
- Flask-WTF, Flask-Limiter, and Flask-Talisman
- Optional Groq or Google AI Studio free-tier APIs
- Built-in local fallback concierge with no API dependency

## Local setup
Create and configure `.env` using `.env.example`. Never commit `.env`.

```powershell
Copy-Item .env.example .env
.\.venv\Scripts\Activate.ps1
python app.py
```

Open `http://127.0.0.1:5000`.

## Optional AI services
Groq and Google AI Studio are optional and may have provider-specific free-tier limits or future
pricing. The built-in concierge remains available without either service.
