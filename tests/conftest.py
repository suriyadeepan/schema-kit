from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine


@pytest.fixture(scope="session")
def postgres_engine():
    try:
        import docker
        os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
        from testcontainers.community.postgres import PostgresContainer

        client = docker.from_env()
        client.ping()
    except Exception as exc:
        pytest.skip(f"Docker is unavailable for PostgreSQL integration test: {type(exc).__name__}")
    with PostgresContainer("postgres:17.6-alpine") as postgres:
        url = postgres.get_connection_url().replace("postgresql+psycopg2://", "postgresql+psycopg://")
        engine = create_engine(url)
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE customers (id integer PRIMARY KEY, name varchar(40), ssn varchar(20), created_at date, balance numeric(9,2) CHECK (balance >= 0))")
            connection.exec_driver_sql("INSERT INTO customers VALUES (1, 'Ada', '123-45-6789', '2020-01-01', 10.25), (2, 'Lin', '987-65-4321', NULL, 20.75)")
            connection.exec_driver_sql("CREATE TABLE accounts (id integer PRIMARY KEY, customer_id integer REFERENCES customers(id), status varchar(10))")
            connection.exec_driver_sql("CREATE INDEX account_status_idx ON accounts(status)")
            connection.exec_driver_sql("INSERT INTO accounts VALUES (1, 1, 'open'), (2, 1, 'open'), (3, 2, 'closed')")
        try:
            yield engine
        finally:
            engine.dispose()
