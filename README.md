# Marketplace Backend

Django REST API for an OLX-style marketplace where every user can buy and sell.

## Requirements

- Python 3.14
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL

## Setup

```bash
uv sync
cp .env.example .env
createdb marketplace
uv run python manage.py migrate
uv run pre-commit install
uv run python manage.py runserver
```

Fill in `.env` before running the server. Generate a secret key with:

```bash
uv run python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

API docs are served at `/api/docs/` while the server is running.

With `DEBUG=True`, Silk is available at `/silk/` for request and query profiling,
and Django Debug Toolbar appears on HTML pages (admin, browsable API).

## Demo data

```bash
uv run python manage.py seed
```

Creates demo users, products with photos, orders in every status, reviews, carts and
chats (only with `DEBUG=True`). Running it again replaces the previous demo data; your own
data is never touched. Log in as `+16505550000` (the OTP prints in the `runserver` console).
Options: `--users`, `--products`, `--orders`, `--conversations`, `--no-images`.
If you bought from or chatted with a demo user, re-seeding stops instead of deleting that
order or chat; add `--force` to delete them anyway.

## Tests

```bash
uv run pytest
uv run pytest --cov
```

Test data is built with factory_boy factories in each app's `tests/factories.py`.
Shared fixtures (`user`, `api_client`, `auth_client`) live in `conftest.py`.

## Code quality

```bash
uv run ruff check .
uv run ruff format .
uv run pre-commit run --all-files
```
