"""Gunicorn settings, loaded automatically from the working directory (backend/)."""


def post_fork(server, worker):
    # The master may have imported the app (and opened DB connections) before forking:
    # never share those sockets with the child.
    from app.database import db
    try:
        from wsgi import app as flask_app
        with flask_app.app_context():
            db.engine.dispose(close=False)
    except Exception:  # noqa: BLE001
        pass


def post_worker_init(worker):
    # Start the sending engine inside the worker process that serves requests, so it survives
    # the fork and /api/health reports it correctly.
    from app.workers.runner import start_worker
    from wsgi import app as flask_app
    if flask_app.config["WORKER_ENABLED"]:
        start_worker(flask_app)
