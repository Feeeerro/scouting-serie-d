import sqlite3
from hashlib import sha256

import pytest

from scoring.sources.transfermarkt import load_tables
from scoring.sources import SOURCES


def test_load_tables_returns_all_tables(real_db):
    t = load_tables(real_db)
    assert set(t) == {"players", "teams", "team_names", "player_stats", "standings"}
    assert len(t["players"]) == 4343


def test_load_tables_does_not_modify_db(real_db):
    before = sha256(real_db.read_bytes()).hexdigest()
    load_tables(real_db)
    assert sha256(real_db.read_bytes()).hexdigest() == before


def test_read_only_uri_rejects_writes(mini_db):
    con = sqlite3.connect(f"file:{mini_db.as_posix()}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        con.execute("create table x(a)")
    con.close()


def test_source_registry_has_transfermarkt():
    assert SOURCES["transfermarkt_sqlite"] is load_tables


def test_config_has_weights_for_every_role_group(cfg):
    for axis in ("rendimento", "mercato"):
        assert set(cfg["weights"][axis]) == set(cfg["roles"]) | {"GEN"}


def test_config_weights_are_positive(cfg):
    for axis in ("rendimento", "mercato"):
        for group, w in cfg["weights"][axis].items():
            assert w and all(v > 0 for v in w.values()), (axis, group)
