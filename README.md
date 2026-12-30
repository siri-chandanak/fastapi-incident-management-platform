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

## Project Status

Under active development.