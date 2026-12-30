# Incident Management Platform

A full-stack incident tracking platform for engineering
and DevOps teams.

## Technology Stack

- Python
- FastAPI
- PostgreSQL
- SQLAlchemy
- Redis
- AWS S3
- Jinja2
- Docker
- GitHub Actions

## Local Development

### Install dependencies

pip install -e ".[dev]"

### Run the application

python -m uvicorn incident_platform.main:app --reload

### Run tests

python -m pytest -v

## API Documentation

http://localhost:8000/docs

## Database Infrastructure

The application uses PostgreSQL 16 with SQLAlchemy
asynchronous database access and asyncpg.

### Start PostgreSQL

docker compose up -d postgres

### Check database status

docker compose ps

### Stop infrastructure

docker compose down

### Database connection

Host: 127.0.0.1
Port: 5433
Database: incident_db

Credentials are configured through environment variables.
Copy .env.example to .env before starting the application.

## Health Endpoints

- GET /health/live: Application liveness
- GET /health/ready: Database readiness

The readiness endpoint returns HTTP 503 when PostgreSQL
is unavailable.

## Project Status

Under active development.