"""WSGI entrypoint for running AI Trip Generator in production.

Use a production WSGI server such as Waitress (Windows) or Gunicorn (Linux).

Example (Waitress):
  python -m waitress --listen=0.0.0.0:5000 wsgi:app

Example (Gunicorn, Linux/macOS):
  gunicorn -b 0.0.0.0:5000 wsgi:app
"""

from backend.app import app  # noqa: E402


if __name__ == "__main__":
    app.run(debug=False)
