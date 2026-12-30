"""Database configuration and transaction lifecycles."""

import os
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv
from mysql.connector import Error
from mysql.connector.pooling import MySQLConnectionPool


class DatabaseConnectionError(RuntimeError):
    """The database connection or transaction failed."""


class DatabaseManager:
    def __init__(self, *, reporting=False):
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        reporting_user = os.getenv("DASHBOARD_DB_USER") if reporting else None
        user = reporting_user or os.getenv("DB_USER")
        password_key = "DASHBOARD_DB_PASSWORD" if reporting_user else "DB_PASSWORD"
        if not user:
            raise DatabaseConnectionError("Set DB_USER in the project .env file.")
        try:
            self._pool = MySQLConnectionPool(
                pool_size=1,
                host=os.getenv("DB_HOST", "127.0.0.1"),
                port=int(os.getenv("DB_PORT", "3306")),
                user=user,
                password=os.getenv(password_key, ""),
                connection_timeout=5,
                autocommit=False,
            )
        except ValueError as error:
            raise DatabaseConnectionError("DB_PORT must be a valid port number.") from error
        except Error as error:
            raise DatabaseConnectionError(f"Could not connect to MySQL ({error.errno}).") from error

    @contextmanager
    def transaction(self, *, readonly=False):
        try:
            connection = self._pool.get_connection()
            try:
                connection.start_transaction(readonly=readonly)
                with connection.cursor() as cursor:
                    yield cursor
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()
        except Error as error:
            raise DatabaseConnectionError(f"MySQL transaction failed ({error.errno}).") from error
