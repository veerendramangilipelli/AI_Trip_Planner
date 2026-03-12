"""Configuration values for the AI Trip Generator backend.

This module is intentionally small and only contains settings that are used across
multiple backend modules.
"""

import os

from dotenv import load_dotenv

load_dotenv()

# Flask
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev_secret")

# OpenStreetMap / Nominatim
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

# List of public Overpass endpoints (some may be down or rate limited)
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.openstreetmap.ru/cgi/interpreter",
]

# Retry/backoff settings for Overpass requests
MAX_OVERPASS_RETRIES = 3
BACKOFF_BASE_SECONDS = 1

# Simple in-memory cache to reduce repeated Overpass calls
OVERPASS_CACHE: dict = {}
OVERPASS_CACHE_TTL = 600  # seconds

# How many results to request per category from Overpass. Higher numbers give more places.
OVERPASS_MAX_RESULTS = 200

# Default search radius (meters) around the destination.
SEARCH_RADIUS = 10000

# Optional Google Maps client (for ratings + reviews).
# Configure via GOOGLE_MAPS_API_KEY (preferred) or GMAPS_API_KEY (legacy .env file).
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY") or os.getenv("GMAPS_API_KEY")

# File storage
DATA_FOLDER = os.path.join(os.path.dirname(__file__), "..", "data")
SAVE_FILE = os.path.join(DATA_FOLDER, "saved_trips.json")

# Broad “popular places” categories for general travel recommendations
CATEGORY_TAGS = {
    "tourist_attraction": [
        ("tourism", "attraction"),
        ("tourism", "viewpoint"),
        ("tourism", "museum"),
        ("tourism", "gallery"),
        ("tourism", "zoo"),
        ("tourism", "theme_park"),
        ("tourism", "aquarium"),
    ],
    "natural": [
        ("natural", "beach"),
        ("natural", "water"),
        ("natural", "cape"),
        ("natural", "sand"),
    ],
    "historic": [
        ("historic", "monument"),
        ("historic", "castle"),
        ("historic", "fort"),
        ("historic", "archaeological_site"),
    ],
    "leisure": [
        ("leisure", "park"),
        ("leisure", "garden"),
        ("leisure", "stadium"),
        ("leisure", "water_park"),
    ],
    "amenity": [
        ("amenity", "cafe"),
        ("amenity", "restaurant"),
        ("amenity", "bar"),
        ("amenity", "fast_food"),
    ],
    "site": [
        ("tourism", "viewpoint"),
        ("tourism", "picnic_site"),
        ("tourism", "information"),
        ("tourism", "hotel"),
    ],
}

DEFAULT_CATEGORIES = list(CATEGORY_TAGS.keys())
