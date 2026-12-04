# Schema per tenant with django-tenants

This independent project uses one PostgreSQL database with a `public` schema and one schema per tenant, such as `company_a`, `company_b`, or `company_c`. `customers.Client` extends `TenantMixin`; `customers.Domain` extends `DomainMixin`; Django-tenants creates schemas and maps hostnames to tenants. `UserTenant`, Django auth, sessions, and DRF tokens are shared tables in `public`. `BlogPost` is a tenant app, so its table is created separately in every tenant schema. Author is stored as a username because blog tables are tenant-local while users are shared.

## Configure and migrate

Install this folder's requirements, start PostgreSQL from this repository with `docker compose up -d postgres`, and set `POSTGRES_DB=schema_tenants`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, and a strong `DJANGO_SECRET_KEY`. Run `python manage.py migrate_schemas --shared` to create the public tables, then create the public tenant/domain record using a Django shell:

```python
from customers.models import Client, Domain

public, _ = Client.objects.get_or_create(
    schema_name="public", defaults={"name": "Public"}
)
Domain.objects.get_or_create(
    domain="localhost", defaults={"tenant": public, "is_primary": True}
)
```

The project tests use `django_tenants.test.cases.TenantTestCase`, which creates and drops test schemas; run `python manage.py test` against PostgreSQL. Schema DDL, search paths, and middleware behavior are PostgreSQL-specific, so SQLite is not a valid substitute for these integration tests.

## Tenant identification and ORM behavior

`TenantMainMiddleware` must stay first in `MIDDLEWARE`. It resolves the HTTP hostname through the shared `Domain` table, binds that tenant to the connection, and selects the tenant schema. The PostgreSQL backend sets `search_path` to the selected schema (with `public` available as fallback). Django ORM SQL such as `BlogPost.objects.filter(...)` then runs without a tenant column: PostgreSQL resolves `blog_blogpost` inside the selected schema. The identical `/api/posts/` URL consequently returns different rows on `company-a.localhost` and `company-b.localhost`. The schema name is from the trusted Domain-to-Client record and never from a query parameter.

Tokens and user records live in `public`. Blog permission checks require the authenticated user to have a `UserTenant` membership for the tenant selected by hostname. An authenticated user accessing another company's hostname receives 403. Blog posts use UUID IDs, so using a Company B post ID on Company A's hostname also returns 404.

## Tenant registration and API examples

Call `POST http://localhost:8000/api/register/` with `{"tenant_name":"Company A","tenant_slug":"company-a","username":"alice","password":"safe-password"}`. Registration validates name, hostname slug, and username, creates `Client(schema_name="company_a")`, then `Domain(domain="company-a.localhost")`; saving the TenantMixin creates the schema and migrates tenant apps. It then creates the centrally stored Django user with `create_user`, an admin membership, and a DRF token. Names/usernames are globally unique in this example. To register Company B repeat with `company-b`, `bob`, etc. Login is `POST /api/login/` with username/password.

Use the returned `Authorization: Token TOKEN` on post APIs. `POST /api/posts/` with `{"title":"Hello","content":"First post"}` creates a row in the hostname-selected schema. `GET /api/posts/` lists that schema's rows. `GET`, `PUT`, `PATCH`, and `DELETE /api/posts/ID/` use that same schema. For example:

```sh
curl -H 'Authorization: Token TOKEN_A' -H 'Content-Type: application/json' \
  -d '{"title":"A post","content":"Company A text"}' http://company-a.localhost:8000/api/posts/
curl -H 'Authorization: Token TOKEN_B' http://company-b.localhost:8000/api/posts/
```

For custom production domains, register a verified domain through an administrative workflow; this public registration endpoint only creates the `.localhost` development domain.

## Migrations and tradeoffs

Run `python manage.py makemigrations customers blog` after changing models. Apply shared app migrations with `python manage.py migrate_schemas --shared`. Apply tenant app migrations to all tenant schemas with `python manage.py migrate_schemas`; django-tenants switches schema/search_path as it migrates each tenant. A newly registered schema automatically runs its tenant migrations. This architecture provides schema-level namespace and data separation with one database, and makes per-tenant schema provisioning straightforward. It depends on PostgreSQL and tenant-aware tooling, and migrating hundreds/thousands of schemas can be slow. Choose it when PostgreSQL schema separation is useful and all tenants can share one database server.

## Pre-commit

Install with `pip install -r requirements-dev.txt`, then `pre-commit install --config .pre-commit-config.yaml`. Run `pre-commit run --config .pre-commit-config.yaml --all-files` to run Ruff lint/format and the YAML, whitespace, conflict-marker, and large-file checks.
