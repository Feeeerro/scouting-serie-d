"""Data sources registry. A new data source = a new module + one entry here."""
from scoring.sources.transfermarkt import load_tables

SOURCES = {"transfermarkt_sqlite": load_tables}
