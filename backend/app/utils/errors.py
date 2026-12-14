from flask import jsonify


class APIError(Exception):
    def __init__(self, message: str, status: int = 400, details=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.details = details


def register_error_handlers(app):
    @app.errorhandler(APIError)
    def _api_error(err: APIError):
        payload = {"error": err.message}
        if err.details is not None:
            payload["details"] = err.details
        return jsonify(payload), err.status

    @app.errorhandler(404)
    def _not_found(_):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(405)
    def _method(_):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(413)
    def _too_large(_):
        mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        return jsonify({"error": f"File is too large (max {mb} MB)"}), 413

    @app.errorhandler(429)
    def _rate(err):
        return jsonify({"error": f"Too many requests: {err.description}"}), 429

    @app.errorhandler(500)
    def _server(_):
        return jsonify({"error": "Internal server error"}), 500
