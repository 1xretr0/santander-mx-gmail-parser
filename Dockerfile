FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --uid 1000 --create-home app && mkdir -p /data && chown app /data
USER app
ENV PORT=5000 TOKEN_PATH=/data/token.json
EXPOSE 5000
CMD ["sh", "-c", "exec gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --timeout 300"]
