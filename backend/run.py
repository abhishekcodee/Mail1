"""Local development server (Windows / macOS / Linux): python run.py"""
import os

from app import create_app, ensure_admin
from app.workers.runner import start_worker

app = create_app()

if __name__ == "__main__":
    ensure_admin(app)
    # With the auto-reloader the code runs twice; start the worker only in the serving child process.
    if app.config["WORKER_ENABLED"] and (not app.debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true"):
        start_worker(app)
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=app.debug)
