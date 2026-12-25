"""A database that several threads ask: the window reads a word while a search, a drill or a graph goes through the texts. On
one connection their answers get mixed up, so that one is told about the other's word. So they take turns, and each has all
of its answer before the next one asks.

Standard library only: the import tool runs this from OdyCy's Python too."""
from __future__ import annotations

import sqlite3
import threading


class Rows(list):
    """An answer, whole. It can be asked for its rows as a cursor can."""

    def fetchall(self) -> list:
        """Every row."""
        return self

    def fetchone(self):
        """The first row, or None if there isn't one."""
        return self[0] if self else None


class Shared:
    """A connection, opened with check_same_thread=False, to ask in any thread."""

    def __init__(self, db: sqlite3.Connection):
        self._db = db
        self._turn = threading.Lock()

    def execute(self, sql: str, args=()) -> Rows:
        """Ask, when it's this thread's turn. (All the rows are read, so ask for no more of them than are needed.)"""
        with self._turn:
            return Rows(self._db.execute(sql, args).fetchall())

    def close(self):
        """Close it, once whoever is asking has their answer."""
        with self._turn:
            self._db.close()
