"""The tables of the signals area. Times are whole seconds since 1970-01-01 UTC."""
from ..pkg.db import Database

FLIGHT_LOAD = """
CREATE TABLE signals_flight_load (
    run INTEGER NOT NULL,
    since INTEGER NOT NULL,
    until INTEGER,
    load TEXT NOT NULL CHECK (load IN ('low', 'normal', 'peak')),
    PRIMARY KEY (run, since)
) STRICT;
"""
# since, until: the hours that the plan covers; confirmed: the time up to which its data is known.
# Runs without a plan may have a stated flight load instead.
PLAN = """
CREATE TABLE signals_flight_plan (
    run INTEGER PRIMARY KEY,
    since INTEGER NOT NULL,
    until INTEGER NOT NULL,
    confirmed INTEGER NOT NULL
) STRICT;
CREATE TABLE signals_flight (
    run INTEGER NOT NULL,
    number TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('arrival', 'departure')),
    planned INTEGER NOT NULL,
    expected INTEGER NOT NULL,
    gate TEXT NOT NULL,
    belt TEXT,
    passengers INTEGER NOT NULL,
    PRIMARY KEY (run, number)
) STRICT;
CREATE INDEX signals_flight_time ON signals_flight (run, expected);
CREATE TABLE signals_flight_change (
    run INTEGER NOT NULL,
    number TEXT NOT NULL,
    at INTEGER NOT NULL,
    field TEXT NOT NULL,
    before ANY,
    after ANY
) STRICT;
"""
FORECAST = """
-- Forecasts of earlier versions, which compared them with counts. Only removed after their time.
CREATE TABLE signals_forecast (
    run INTEGER NOT NULL,
    area TEXT NOT NULL,
    at INTEGER NOT NULL,
    value INTEGER NOT NULL,
    low INTEGER NOT NULL,
    high INTEGER NOT NULL,
    PRIMARY KEY (run, area, at)
) STRICT;
"""
RUN_END = "ALTER TABLE signals_run ADD COLUMN ended INTEGER;"  # a run that ended gets no more readings
TURN = "ALTER TABLE signals_flight ADD COLUMN turn TEXT;"  # the other flight of the same aircraft at the same gate
SCHEMA = """
CREATE TABLE signals_run (
    number INTEGER PRIMARY KEY,
    started INTEGER NOT NULL,
    now INTEGER NOT NULL
) STRICT;
CREATE TABLE signals_point (
    number INTEGER PRIMARY KEY,
    resource TEXT NOT NULL,
    metric TEXT NOT NULL,
    UNIQUE (resource, metric)
) STRICT;
CREATE TABLE signals_reading (
    run INTEGER NOT NULL,
    point INTEGER NOT NULL,
    at INTEGER NOT NULL,
    arrived INTEGER NOT NULL,
    value REAL NOT NULL,
    quality INTEGER NOT NULL,
    PRIMARY KEY (run, point, at)
) STRICT, WITHOUT ROWID;
CREATE TABLE signals_event (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    kind TEXT NOT NULL,
    source TEXT NOT NULL,
    id TEXT NOT NULL,
    resource TEXT NOT NULL,
    at INTEGER NOT NULL,
    arrived INTEGER NOT NULL,
    content TEXT NOT NULL CHECK (json_valid(content)),
    UNIQUE (run, source, id)
) STRICT;
CREATE TABLE signals_source (
    run INTEGER NOT NULL,
    source TEXT NOT NULL,
    covers TEXT NOT NULL,
    resources TEXT,
    point TEXT,
    PRIMARY KEY (run, source)
) STRICT;
CREATE TABLE signals_outage (
    run INTEGER NOT NULL,
    source TEXT NOT NULL,
    since INTEGER NOT NULL,
    until INTEGER,
    arrived INTEGER NOT NULL,
    PRIMARY KEY (run, source, since)
) STRICT;
CREATE TABLE signals_quarantine (
    number INTEGER PRIMARY KEY,
    run INTEGER NOT NULL,
    arrived INTEGER NOT NULL,
    source TEXT,
    reason TEXT NOT NULL,
    reason_values TEXT NOT NULL,
    content TEXT NOT NULL
) STRICT;
CREATE TABLE signals_kept (
    run INTEGER NOT NULL,
    event INTEGER,
    point INTEGER,
    since INTEGER,
    until INTEGER,
    UNIQUE (run, event, point, since, until)
) STRICT;
CREATE INDEX signals_event_resource ON signals_event (run, kind, resource, at);
CREATE INDEX signals_event_time ON signals_event (run, kind, at);
""" + FLIGHT_LOAD + PLAN + FORECAST + RUN_END + TURN
UPGRADES = {2: "ALTER TABLE signals_source ADD COLUMN point TEXT;" + FLIGHT_LOAD, 3: PLAN,
            4: FORECAST, 5: RUN_END, 6: TURN}


class Store(Database):
    def __init__(self, path, create=False, wait=5.0):
        super().__init__(path, area="signals", version=6, schema=SCHEMA, create=create, wait=wait,
                         upgrades=UPGRADES)
