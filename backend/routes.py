"""Flask route definitions for the AI Trip Generator."""

from datetime import date
import time

from flask import Blueprint, redirect, render_template, request, url_for

from . import config, model, utils

bp = Blueprint("main", __name__)


@bp.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        destination = request.form.get("destination")
        days = int(request.form.get("days", "1"))
        return redirect(url_for("main.plan", dest=destination, days=days))
    return render_template("index.html")


@bp.route("/dashboard")
def dashboard():
    q = request.args.get("q", "").strip()
    if not q:
        return redirect(url_for("main.index"))

    parsed = model.parse_smart_query(q)
    dest = parsed.get("destination")
    days = parsed.get("days") or 1
    budget = parsed.get("budget")

    dest_location = model.nominatim_geocode(dest)
    if not dest_location:
        return "Destination not found", 400

    # For dashboard, query a broad set of categories to build a full list of places.
    cats = config.DEFAULT_CATEGORIES
    places = {}
    for cat in cats:
        try:
            places[cat] = model.overpass_search(
                dest_location["lat"], dest_location["lng"], config.SEARCH_RADIUS, cat
            )
        except Exception as e:
            # Specific rate-limit handling for Overpass
            if hasattr(e, "response") and getattr(e.response, "status_code", None) == 429:
                return (
                    "Overpass rate limit reached (too many requests). Please wait a minute and try again.",
                    503,
                )
            raise

    # Flatten and deduplicate places from all categories
    all_places = []
    seen = set()
    for items in places.values():
        for p in items:
            geom = p.get("geometry") or {}
            key = (p.get("name"), geom.get("lat"), geom.get("lng"))
            if key in seen:
                continue
            seen.add(key)
            dist = None
            if geom.get("lat") and geom.get("lng"):
                dist = model.haversine(
                    dest_location["lat"], dest_location["lng"], geom["lat"], geom["lng"]
                )
            p["_distance"] = dist
            all_places.append(p)

    # If no places found, fall back to any named OSM element (local + non-local places)
    if not all_places:
        all_places = model.overpass_search_any_named(
            dest_location["lat"], dest_location["lng"], config.SEARCH_RADIUS
        )

    # Sort by proximity to destination
    all_places.sort(key=lambda p: p.get("_distance") or 0)

    # Distribute across days (round-robin) so each day has a mix.
    itinerary = [{"day": i + 1, "activities": []} for i in range(days)]
    for idx, p in enumerate(all_places):
        itinerary[idx % days]["activities"].append(p)

    total_places = len(all_places)

    budget_info = model.estimate_budget(days, budget)
    weather = []
    try:
        weather = model.get_weather(dest_location["lat"], dest_location["lng"], days)
    except Exception:
        weather = []

    return render_template(
        "dashboard.html",
        query=q,
        dest=dest,
        days=days,
        budget_info=budget_info,
        itinerary=itinerary,
        places=places,
        total_places=total_places,
        weather=weather,
        dest_location=dest_location,
        google_maps_api_key=config.GOOGLE_MAPS_API_KEY,
    )


@bp.route("/trips")
def trips():
    saved = utils.load_saved_trips()
    return render_template("trips.html", trips=saved)


@bp.route("/save-trip", methods=["POST"])
def save_trip():
    q = request.form.get("q")
    if not q:
        return redirect(url_for("main.index"))

    parsed = model.parse_smart_query(q)
    dest = parsed.get("destination")
    days = parsed.get("days") or 1
    budget = parsed.get("budget")

    trip = model.compute_trip(dest, days, config.DEFAULT_CATEGORIES)
    if not trip:
        return "Destination not found", 400

    budget_info = model.estimate_budget(days, budget)
    weather = []
    try:
        weather = model.get_weather(trip["dest_location"]["lat"], trip["dest_location"]["lng"], days)
    except Exception:
        weather = []

    # Flatten all places (dedupe by name+coords)
    all_places = []
    seen = set()
    for items in trip["places"].values():
        for p in items:
            geom = p.get("geometry") or {}
            key = (p.get("name"), geom.get("lat"), geom.get("lng"))
            if key in seen:
                continue
            seen.add(key)
            all_places.append(p)

    record = {
        "id": int(time.time() * 1000),
        "created_at": date.today().isoformat(),
        "query": q,
        "destination": dest,
        "days": days,
        "budget": budget,
        "budget_info": budget_info,
        "weather": weather,
        "dest_location": trip["dest_location"],
        "places": trip["places"],
        "all_places": all_places,
        "total_places": len(all_places),
        "itinerary": trip["itinerary"],
    }
    utils.save_trip_record(record)
    return redirect(url_for("main.trips"))


@bp.route("/plan")
def plan():
    dest = request.args.get("dest")
    days = int(request.args.get("days", "1"))

    # Redirect classic planner to the same dashboard view as the smart query.
    q = f"Plan {days} days in {dest}"
    return redirect(url_for("main.dashboard", q=q))
