"""The tables of the simulation area."""
from ..pkg.db import Database

RUN = """
CREATE TABLE simulation_run (
    run INTEGER PRIMARY KEY,
    scenario TEXT NOT NULL,
    seed INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('running', 'waiting', 'finished', 'stopped')),
    score TEXT,
    content TEXT
) STRICT;
"""
SETTINGS = """
ALTER TABLE simulation_run ADD COLUMN settings TEXT;
ALTER TABLE simulation_run ADD COLUMN recorded TEXT;
"""  # what can change the result, and when it began
OPERATION = """
CREATE TABLE simulation_operation (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL REFERENCES simulation_run (run),
    at INTEGER NOT NULL,
    do TEXT NOT NULL,
    target TEXT NOT NULL,
    result TEXT NOT NULL CHECK (result IN ('done', 'no_effect', 'not_completed'))
) STRICT;
"""
UPGRADES = {2: f"""
ALTER TABLE simulation_run RENAME TO simulation_before;
{RUN}
INSERT INTO simulation_run SELECT run, scenario, seed, state, score, NULL FROM simulation_before;
DROP TABLE simulation_before;
{OPERATION}""",
            3: SETTINGS,
            # runs that are over: the signals area keeps when they ended since its version 5
            4: "UPDATE signals_run SET ended = now WHERE ended IS NULL"
               " AND number IN (SELECT run FROM simulation_run WHERE state IN ('finished', 'stopped'));"}


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="simulation", version=4, schema=RUN + SETTINGS + OPERATION, create=create, wait=wait,
                         upgrades=UPGRADES)
