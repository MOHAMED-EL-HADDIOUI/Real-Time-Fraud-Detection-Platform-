FROM python:3.11-slim

WORKDIR /app
# Install from pyproject.toml so image dependencies can never drift from the
# pinned versions the code is validated against.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir --timeout 120 --retries 10 . \
    && addgroup --system app && adduser --system --ingroup app app \
    && chown -R app:app /app
ENV PYTHONPATH=/app/src
USER app
EXPOSE 8080
CMD ["uvicorn", "fraud_platform.api.app:app", "--host", "0.0.0.0", "--port", "8080"]
