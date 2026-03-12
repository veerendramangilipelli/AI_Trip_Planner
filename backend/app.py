import os
import sys
from pathlib import Path

from flask import Flask
from dotenv import load_dotenv

load_dotenv()

# Ensure the project root is on sys.path so we can import backend.* when running
# `python backend/app.py` (not just `python -m backend.app`).
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

BASE_DIR = os.path.dirname(__file__)
FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "frontend"))
STATIC_DIR = os.path.join(FRONTEND_DIR, "static")

app = Flask(
    __name__,
    template_folder=FRONTEND_DIR,
    static_folder=STATIC_DIR,
    static_url_path="/static",
)

# Register routes
# Use absolute import so this file can be run directly (python backend/app.py)
from backend.routes import bp as main_bp
app.register_blueprint(main_bp)


if __name__ == "__main__":
    app.run(debug=True)
