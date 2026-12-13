import os
import re
from datetime import datetime, timedelta
import requests
from database import (
    BOOKING_DURATION_MINUTES,
    TABLE_CAPACITIES,
    get_available_tables,
    get_occupancy_insights,
)


def _offline_smart_engine(user_message: str, insights: dict) -> str:
    """
    100% Free Built-In Intelligent Concierge (Zero external API keys or billing required).
    Checks live SQLite availability, parses guest counts/dates, and answers policy questions.
    """
    msg = user_message.lower()

    # Detect guest count mentioned in question (e.g., "for 4", "6 guests")
    guest_match = re.search(r"\b([1-9]|1[0-2])\s*(guests?|people|persons|pax|of us)?\b", msg)
    guests = int(guest_match.group(1)) if guest_match else None

    # Live availability check for today or tomorrow
    if any(w in msg for w in ["available", "free", "open", "slot", "tonight", "today", "tomorrow", "book"]):
        target_day = datetime.now() + (timedelta(days=1) if "tomorrow" in msg else timedelta(days=0))
        sample_hour = 19 if "dinner" in msg or "tonight" in msg or "evening" in msg else 13 if "lunch" in msg else 19
        check_dt = target_day.replace(hour=sample_hour, minute=0, second=0, microsecond=0)
        if check_dt <= datetime.now():
            check_dt = datetime.now() + timedelta(hours=1)
        check_guests = guests if (guests and guests <= 6) else 2
        open_tables = get_available_tables(check_dt, check_guests)
        day_label = "tomorrow" if "tomorrow" in msg else "today"
        if open_tables:
            return (
                f"Yes! For {day_label} around {check_dt.strftime('%H:%M')}, we currently have "
                f"{len(open_tables)} table(s) open for {check_guests} guests (Tables: {', '.join('#'+str(t) for t in open_tables)}). "
                "Use the booking form to lock in your exact time!"
            )
        return (
            f"Tables around {check_dt.strftime('%H:%M')} {day_label} are filling up fast. "
            "Try selecting your preferred time in the form—our smart scheduler will automatically suggest the closest open slots!"
        )

    if guests and guests > max(TABLE_CAPACITIES):
        return (
            f"Our largest single table seats up to {max(TABLE_CAPACITIES)} guests. "
            f"For a group of {guests}, we recommend placing two separate reservations for adjacent tables!"
        )

    if any(w in msg for w in ["large", "group", "party", "family", "capacity", "table", "seat"]):
        return (
            f"We have {len(TABLE_CAPACITIES)} tables: three 2-seaters, two 4-seaters, and one 6-seater "
            f"(maximum {max(TABLE_CAPACITIES)} guests per table)."
        )

    if any(w in msg for w in ["duration", "long", "minutes", "hours", "stay", "time"]):
        return (
            f"Every reservation includes a {BOOKING_DURATION_MINUTES}-minute dining window, "
            "giving you plenty of time to enjoy your meal."
        )

    if any(w in msg for w in ["busy", "peak", "crowd", "status"]):
        return (
            f"We currently have {insights['confirmed_bookings']} confirmed upcoming bookings "
            f"across our {insights['total_tables']} tables. Booking ahead guarantees instant table assignment!"
        )

    return (
        f"I can help check live table availability, seating capacities (2 to {max(TABLE_CAPACITIES)} guests), "
        f"or our {BOOKING_DURATION_MINUTES}-minute dining sessions. Try asking: 'Do you have a table for 4 tonight?'"
    )


def ask_ai_concierge(user_message: str) -> str:
    """
    Uses 100% Free-Tier LLM APIs (Groq or Google AI Studio) if configured in .env,
    and automatically uses the built-in zero-cost Intelligent Engine when no API key is set.
    """
    user_message = (user_message or "").strip()[:400]
    if not user_message:
        return "Please enter a question about table availability, group sizes, or dining hours."

    insights = get_occupancy_insights()
    system_prompt = (
        f"You are a concise, friendly AI Restaurant Concierge. "
        f"Restaurant setup: {len(TABLE_CAPACITIES)} tables with capacities {TABLE_CAPACITIES}. "
        f"Booking duration: {BOOKING_DURATION_MINUTES} minutes. "
        f"Active confirmed reservations: {insights['confirmed_bookings']}. "
        "Keep answers under 3 sentences."
    )

    # 1. Optional Free Groq API (Free tier requires no credit card)
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        try:
            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": "llama-3.1-8b-instant",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                    "max_tokens": 180,
                },
                timeout=8,
            )
            if resp.ok:
                return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            pass

    # 2. Optional Free Google AI Studio Gemini API (Free tier requires no credit card)
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
            resp = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\nGuest: {user_message}"}]}]
                },
                timeout=8,
            )
            if resp.ok:
                return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            pass

    # 3. Built-in 100% Free Local Intelligent Engine (Always works with $0 cost)
    return _offline_smart_engine(user_message, insights)
