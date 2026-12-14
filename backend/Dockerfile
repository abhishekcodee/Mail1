# Optional container image (Render can also build natively from render.yaml without Docker).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "flask --app app:create_app db upgrade && gunicorn wsgi:app --workers 1 --threads 8 --timeout 120 --bind 0.0.0.0:${PORT:-8000}"]
