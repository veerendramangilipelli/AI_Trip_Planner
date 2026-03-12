"""AI & recommendation logic for the Trip Generator."""

from __future__ import annotations

import time
import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import requests

from . import config

try:
    import googlemaps  # type: ignore

    _gmaps = googlemaps.Client(key=config.GOOGLE_MAPS_API_KEY) if config.GOOGLE_MAPS_API_KEY else None
except Exception:
    _gmaps = None


def nominatim_geocode(query: str) -> Optional[Dict[str, Any]]:
    resp = requests.get(
        config.NOMINATIM_URL,
        params={"q": query, "format": "json", "limit": 1},
        headers={"User-Agent": "AI Trip Generator"},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data:
        return None
    return {
        "lat": float(data[0]["lat"]),
        "lng": float(data[0]["lon"]),
        "display_name": data[0].get("display_name"),
    }


def parse_smart_query(text: str) -> Dict[str, Any]:
    """Parse a natural query for destination, days, and budget."""
    text = text.strip().lower()
    result = {
        "destination": None,
        "days": None,
        "budget": None,
        "mode": "smart",
    }

    # days (e.g., "3 days", "2 day")
    m = re.search(r"(\d+)\s*days?", text)
    if m:
        result["days"] = int(m.group(1))

    # budget (e.g., "under ₹5000" or "under 5000")
    m = re.search(r"under\s*[₹$]?\s*(\d+)", text)
    if m:
        result["budget"] = int(m.group(1))

    # destination (look for "in <place>" or "to <place>")
    m = re.search(r"(?:in|to)\s+([a-zA-Z\s]+)$", text)
    if m:
        result["destination"] = m.group(1).strip().title()

    # fallback: if nothing detected, treat entire text as destination
    if not result["destination"]:
        # remove leading verbs
        result["destination"] = re.sub(r"^(plan|book|create|organize)\s+", "", text).strip().title()

    return result


def estimate_budget(days: int, budget: Optional[int]) -> Dict[str, Any]:
    """Estimate a rough budget breakdown for the trip."""
    # Rough per-day estimates (INR style):
    per_day = {
        "travel": 800,
        "food": 800,
        "stay": 2200,
        "tickets": 600,
    }
    total = sum(per_day.values()) * max(1, days)
    return {
        "days": days,
        "per_day": per_day,
        "total": total,
        "budget": budget,
        "remaining": None if budget is None else budget - total,
        "status": (
            "unknown" if budget is None else ("under" if total <= budget else "over")
        ),
    }


def get_weather(lat: float, lon: float, days: int = 3) -> List[Dict[str, Any]]:
    """Fetch a simple weather forecast using Open-Meteo."""
    today = date.today()
    end = today + timedelta(days=days - 1)
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,weathercode",
        "timezone": "auto",
        "start_date": today.isoformat(),
        "end_date": end.isoformat(),
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    days_data: List[Dict[str, Any]] = []
    for i, date_str in enumerate(data.get("daily", {}).get("time", [])):
        days_data.append({
            "date": date_str,
            "max": data["daily"]["temperature_2m_max"][i],
            "min": data["daily"]["temperature_2m_min"][i],
            "code": data["daily"]["weathercode"][i],
        })

    return days_data


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return distance (meters) between two lat/lng points."""
    from math import radians, cos, sin, asin, sqrt

    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * asin(sqrt(a))
    return 6371000 * c


def optimize_route(points: List[Dict[str, float]], start: Dict[str, float]) -> List[Dict[str, float]]:
    """Greedy nearest-neighbor ordering for a set of points."""
    remaining = points.copy()
    ordered: List[Dict[str, float]] = []
    current = start

    while remaining:
        best = min(
            remaining,
            key=lambda p: haversine(current["lat"], current["lng"], p["lat"], p["lng"]),
        )
        ordered.append(best)
        remaining.remove(best)
        current = best

    return ordered


def fetch_google_rating(name: str, lat: float, lng: float) -> Optional[Dict[str, Any]]:
    """Fetch rating/review count from Google Places if API key is configured."""
    if not _gmaps:
        return None

    try:
        res = _gmaps.places_nearby(location=(lat, lng), radius=2000, keyword=name, language="en")
        results = res.get("results", [])
        if not results:
            return None
        r = results[0]
        return {
            "rating": r.get("rating"),
            "user_ratings_total": r.get("user_ratings_total"),
            "address": r.get("vicinity"),
        }
    except Exception:
        return None


def overpass_search(lat: float, lng: float, radius: int, category: str) -> List[Dict[str, Any]]:
    tags = config.CATEGORY_TAGS.get(category, [])
    if not tags:
        return []

    cache_key = (round(lat, 5), round(lng, 5), radius, category)
    now = time.time()
    cached = config.OVERPASS_CACHE.get(cache_key)
    if cached and now - cached["ts"] < config.OVERPASS_CACHE_TTL:
        return cached["data"]

    query_parts: List[str] = []
    for key, value in tags:
        for element in ["node", "way", "relation"]:
            query_parts.append(
                f"{element}[\"{key}\"=\"{value}\"](around:{radius},{lat},{lng});"
            )

    query = "[out:json][timeout:25];(\n" + "\n".join(query_parts) + "\n);out center %d;" % config.OVERPASS_MAX_RESULTS

    places: List[Dict[str, Any]] = []
    last_error = None

    for endpoint in config.OVERPASS_URLS:
        for attempt in range(1, config.MAX_OVERPASS_RETRIES + 1):
            try:
                resp = requests.post(endpoint, data={"data": query}, timeout=30)
                resp.raise_for_status()
                data = resp.json()
                last_error = None
                break
            except requests.exceptions.HTTPError as exc:
                last_error = exc
                # treat timeout/502/503/504 as transient
                if exc.response is not None and exc.response.status_code in {429, 502, 503, 504}:
                    if attempt < config.MAX_OVERPASS_RETRIES:
                        time.sleep(config.BACKOFF_BASE_SECONDS * attempt)
                        continue
                    else:
                        break
                raise
            except requests.exceptions.RequestException as exc:
                last_error = exc
                if attempt < config.MAX_OVERPASS_RETRIES:
                    time.sleep(config.BACKOFF_BASE_SECONDS * attempt)
                    continue
                break
        if last_error is None:
            break

    if last_error is not None:
        # Return empty list rather than crashing; downstream will show no results.
        return []

    for element in data.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name") or tags.get("name:en")
        if not name:
            continue

        if element.get("type") == "node":
            lat_ = element.get("lat")
            lon_ = element.get("lon")
        else:
            center = element.get("center")
            lat_ = center.get("lat") if center else None
            lon_ = center.get("lon") if center else None

        if lat_ is None or lon_ is None:
            continue

        place: Dict[str, Any] = {
            "name": name,
            "vicinity": tags.get("addr:full") or tags.get("addr:street") or "",
            "geometry": {"lat": float(lat_), "lng": float(lon_)},
        }

        rating = fetch_google_rating(name, float(lat_), float(lon_))
        if rating:
            place["rating"] = rating

        places.append(place)

    config.OVERPASS_CACHE[cache_key] = {"ts": now, "data": places}
    return places


def overpass_search_any_named(lat: float, lng: float, radius: int) -> List[Dict[str, Any]]:
    """Search for any named OSM element within a radius (local + non-local places)."""
    cache_key = (round(lat, 5), round(lng, 5), radius, "__any_named")
    now = time.time()
    cached = config.OVERPASS_CACHE.get(cache_key)
    if cached and now - cached["ts"] < config.OVERPASS_CACHE_TTL:
        return cached["data"]

    query = (
        f"[out:json][timeout:25];(\n"
        f"node(around:{radius},{lat},{lng})[name];\n"
        f"way(around:{radius},{lat},{lng})[name];\n"
        f"relation(around:{radius},{lat},{lng})[name];\n"
        f");out center {config.OVERPASS_MAX_RESULTS};"
    )

    places: List[Dict[str, Any]] = []
    last_error = None
    for endpoint in config.OVERPASS_URLS:
        for attempt in range(1, config.MAX_OVERPASS_RETRIES + 1):
            try:
                resp = requests.post(endpoint, data={"data": query}, timeout=30)
                resp.raise_for_status()
                data = resp.json()
                last_error = None
                break
            except requests.exceptions.RequestException as exc:
                last_error = exc
                if attempt < config.MAX_OVERPASS_RETRIES:
                    time.sleep(config.BACKOFF_BASE_SECONDS * attempt)
                    continue
                break
        if last_error is None:
            break

    if last_error is not None:
        return []

    for element in data.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name") or tags.get("name:en")
        if not name:
            continue

        if element.get("type") == "node":
            lat_ = element.get("lat")
            lon_ = element.get("lon")
        else:
            center = element.get("center")
            lat_ = center.get("lat") if center else None
            lon_ = center.get("lng") if center else None

        if lat_ is None or lon_ is None:
            continue

        place = {
            "name": name,
            "vicinity": tags.get("addr:full") or tags.get("addr:street") or "",
            "geometry": {"lat": float(lat_), "lng": float(lon_)},
        }

        rating = fetch_google_rating(name, float(lat_), float(lon_))
        if rating:
            place["rating"] = rating

        places.append(place)

    config.OVERPASS_CACHE[cache_key] = {"ts": now, "data": places}
    return places


def compute_trip(dest: str, days: int, cats: List[str]) -> Optional[Dict[str, Any]]:
    dest_location = nominatim_geocode(dest)
    if not dest_location:
        return None

    places: Dict[str, List[Dict[str, Any]]] = {}
    for cat in cats:
        places[cat] = overpass_search(dest_location["lat"], dest_location["lng"], 5000, cat)

    itinerary: List[Dict[str, Any]] = []
    for i in range(days):
        day_cats = cats[i % len(cats) :] or cats
        day_plan: List[Dict[str, Any]] = []
        for cat in day_cats:
            if places.get(cat):
                day_plan.append(places[cat][0])

        if day_plan:
            start = dest_location
            points = [p["geometry"] for p in day_plan if p.get("geometry")]
            ordered_points = optimize_route(points, start)
            ordered_plan: List[Dict[str, Any]] = []
            for pt in ordered_points:
                for p in day_plan:
                    if p.get("geometry") and p["geometry"]["lat"] == pt["lat"] and p["geometry"]["lng"] == pt["lng"]:
                        ordered_plan.append(p)
                        break
            day_plan = ordered_plan

        itinerary.append({"day": i + 1, "activities": day_plan})

    return {
        "dest_location": dest_location,
        "places": places,
        "itinerary": itinerary,
    }
