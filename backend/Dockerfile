ARG PYTHON_BASE=python:3.13-slim
FROM ${PYTHON_BASE}
USER root
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app PIP_NO_CACHE_DIR=1 CHAPTER_PATH=/project
WORKDIR /app
COPY requirements.lock ./
RUN pip install -r requirements.lock && (id -u companion >/dev/null 2>&1 || useradd --uid 10001 --create-home companion)
RUN rm -rf /app/companion /app/tests /project/backend /project/profile.json
COPY companion ./companion
COPY tests ./tests
COPY . /project/backend
COPY profile.json /project/profile.json
USER companion
EXPOSE 8001
CMD ["uvicorn", "companion.api:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
