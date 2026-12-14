"""Production entry point: gunicorn wsgi:app"""
from app import create_app, ensure_admin
from app.workers.runner import start_worker

app = create_app()
ensure_admin(app)
if app.config["WORKER_ENABLED"]:
    start_worker(app)
