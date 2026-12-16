"""Production entry point: gunicorn wsgi:app

The background sender is started by gunicorn.conf.py (post_worker_init) inside the serving
worker process, not here: gunicorn may import this module in its master process before forking.
"""
from app import create_app, ensure_admin

app = create_app()
ensure_admin(app)
