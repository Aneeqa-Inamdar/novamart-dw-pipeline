"""ETL stage contract and batched warehouse inserts."""

import logging
from abc import ABC, abstractmethod
from time import perf_counter


class TransformationError(RuntimeError):
    """Source data cannot be mapped or reconciled safely."""


class BaseETL(ABC):
    def __init__(self, cursor):
        self.cursor = cursor

    @abstractmethod
    def extract(self):
        """Read the operational records for the stage."""

    @abstractmethod
    def transform(self, records):
        """Return warehouse rows and the number of source rows cleaned."""

    @abstractmethod
    def load(self, records):
        """Write the transformed rows, returning any keys needed downstream."""

    def run(self):
        started = perf_counter()
        source = self.extract()
        self.extracted = len(source)
        records, cleaned = self.transform(source)
        self.cleaned = cleaned
        self.staged = len(records)
        result = self.load(records)
        logging.info(
            "%s extracted=%d cleaned=%d staged=%d elapsed=%.3fs",
            type(self).__name__, len(source), cleaned, len(records),
            perf_counter() - started,
        )
        return result

    def fetch(self, statement):
        self.cursor.execute(statement)
        return self.cursor.fetchall()

    def upsert(self, table, columns, update_columns, records):
        if not records:
            return
        # Table and column names are fixed by the implementation. Values are bound.
        names = ", ".join(columns)
        parameters = ", ".join(["%s"] * len(columns))
        updates = ", ".join(f"{column} = incoming.{column}" for column in update_columns)
        statement = (
            f"INSERT INTO novamart_dw.{table} ({names}) VALUES ({parameters}) "
            f"AS incoming ON DUPLICATE KEY UPDATE {updates}"
        )
        for offset in range(0, len(records), 500):
            self.cursor.executemany(statement, records[offset:offset + 500])
