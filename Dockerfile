FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn httpx python-multipart
COPY app.py index.html /app/
ARG APP_VERSION=
ARG BUILD_DATE=
ENV APP_VERSION=$APP_VERSION BUILD_DATE=$BUILD_DATE
EXPOSE 8080
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
