"""Run from backend with python -B scripts/check_phase3.py. No external URL accepted."""
import os
from pathlib import Path
import runpy
import secrets
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

if not __debug__:
    raise RuntimeError("Assertions must be enabled")
backend = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend))
os.chdir(backend)


def check_encoded_url():
    """Exercise the actual env.py URL assignment with a real Config and inert context."""
    from alembic.config import Config
    from sqlalchemy.engine import make_url

    synthetic = "postgresql+psycopg://sample%40user:a%25b%40c%3Ad%2Fe@example.invalid/test"
    cfg = Config()
    settings = SimpleNamespace(database_url=synthetic, is_sqlite=False)
    with patch("app.core.config.get_settings", return_value=settings), patch("alembic.context") as ctx:
        ctx.config = cfg
        ctx.is_offline_mode.return_value = True
        runpy.run_path(str(backend / "alembic" / "env.py"))
    restored = cfg.get_main_option("sqlalchemy.url")
    assert restored == synthetic
    parsed = make_url(restored)
    assert parsed.username == "sample@user" and parsed.password == "a%b@c:d/e"
    print("PASS offline Alembic encoded credential round-trip")


def check(directory):
    tempfile.tempdir = directory
    os.environ.update(TEMP=directory, TMP=directory, TMPDIR=directory, SQLITE_TMPDIR=directory)
    from sqlalchemy import inspect
    db = (Path(directory) / "scratch.sqlite").as_posix()

    compiling = True

    def guard(event, args):
        if compiling and event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise RuntimeError("Network disabled during local checks")
        if event == "sqlite3.connect" and Path(args[0]).resolve() != Path(db).resolve():
            raise RuntimeError("Refusing non-scratch SQLite connection")

    sys.addaudithook(guard)
    os.environ.update(DATABASE_URL="sqlite:///" + db, ENVIRONMENT="development",
                      JWT_SECRET_KEY=secrets.token_hex(32), PROMPTSHIELD_SKIP_DOTENV="1",
                      PROMPTSHIELD_MODEL_PATH="", MODEL_PATH="", PROMPTSHIELD_SUBTYPE_MODEL_PATH="")
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from fastapi.testclient import TestClient
    from app.core.database import engine, SessionLocal, Base, _engine_kwargs, _connect_args
    from app.seed.make_admin import create_admin
    from app.main import create_app
    from app.seed.scenarios import seed_scenarios, SCENARIOS
    assert engine.url.database == db
    check_encoded_url()
    cfg = Config("alembic.ini")
    scripts = ScriptDirectory.from_config(cfg)
    head = scripts.get_current_head()
    assert head
    # Compile the full chain with an empty user set for the session-stamp backfill.
    # The mock engine cannot open sockets or execute SQL.
    from sqlalchemy import create_mock_engine
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    url = "postgresql+psycopg://example.invalid/test"
    assert _connect_args(url) == {"connect_timeout": 10, "prepare_threshold": None}
    assert _engine_kwargs(url) == {
        "pool_pre_ping": True, "pool_size": 2, "max_overflow": 0, "pool_timeout": 10,
    }
    assert _connect_args(engine.url.drivername) == {"check_same_thread": False}
    assert _engine_kwargs(engine.url.drivername) == {}
    ddl = []
    mock = create_mock_engine(url, lambda stmt, *a, **kw: ddl.append(str(stmt.compile(dialect=mock.dialect))))
    assert mock.dialect.driver == "psycopg"
    mock.scalars = lambda query: SimpleNamespace(all=lambda: [])
    revisions = list(reversed(list(scripts.walk_revisions())))
    with Operations.context(MigrationContext.configure(mock)):
        for revision in revisions:
            revision.module.upgrade()
    assert any("CREATE TABLE users" in stmt for stmt in ddl)
    print("PostgreSQL compilation:", len(revisions), "revisions,", len(ddl), "statements")
    compiling = False  # Windows asyncio can use a local socket pair for TestClient.
    command.upgrade(cfg, "head")
    assert cfg.get_main_option("sqlalchemy.url") == os.environ["DATABASE_URL"]
    assert set(Base.metadata.tables) == set(inspect(engine).get_table_names()) - {"alembic_version"}
    with SessionLocal() as session:
        assert seed_scenarios(session) == (len(SCENARIOS), 0)
        assert seed_scenarios(session) == (0, len(SCENARIOS))
    print("SQLite head", head, "tables", len(Base.metadata.tables), "scenarios", len(SCENARIOS))
    admin = dict(email="scratch-admin@example.org", password=secrets.token_hex(16))
    with SessionLocal() as session:
        create_admin(session, "Temporary Admin", **admin)
    login = dict(email="demo@example.org", password=secrets.token_hex(16))
    with TestClient(create_app()) as client:
        assert client.post("/api/register", json=dict(name="Phase Three", **login)).status_code == 201
        assert client.get("/api/profile").status_code == 401
        assert client.get("/api/profile", headers={"Authorization": "Bearer invalid"}).status_code == 401
        token = client.post("/api/login", json=login).json()["access_token"]
        headers = {"Authorization": "Bearer " + token}
        assert client.get("/api/profile", headers=headers).json()["email"] == login["email"]
        assert client.get("/api/admin/analytics", headers=headers).status_code == 403
        assert client.get("/api/dashboard", headers=headers).json()["totalAnalyses"] == 0
        # Whole-message greeting uses the existing rule, without loading ML.
        assert client.post("/api/analyze-prompt", headers=headers, json={"prompt": "hi"}).is_success
    engine.dispose()
    with TestClient(create_app()) as client:
        stats = client.get("/api/dashboard", headers=headers).json()
        assert stats["totalAnalyses"] == stats["countsByClass"]["Safe"] == 1
        endpoint = "/api/admin/analytics"
        assert client.get(endpoint).status_code == 401
        assert client.get(endpoint, headers={"Authorization": "Bearer invalid"}).status_code == 401
        response = client.post("/api/login", json=admin)
        assert response.status_code == 200
        admin_headers = {"Authorization": "Bearer " + response.json()["access_token"]}
        report = client.get(endpoint, headers=admin_headers)
        assert report.status_code == 200
        assert report.json()["totalAnalyses"] == 1
        assert report.json()["totalUsers"] == 2
        assert client.post("/api/logout", headers=admin_headers).is_success
        assert client.get(endpoint, headers=admin_headers).status_code == 401
        print("Admin analytics HTTP: missing/invalid/revoked 401, student 403, admin 200")
        assert client.post("/api/logout", headers=headers).is_success
        engine.dispose()
        assert client.get("/api/profile", headers=headers).status_code == 401
    engine.dispose()
    print("PASS registration, login, JWT, role gate, analytics, reconnect and revocation")


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(dir=backend, prefix="phase3-") as scratch:
        assert Path(scratch).resolve().parent == backend
        with patch("psycopg.connect", side_effect=AssertionError("PostgreSQL disabled")) as connect:
            check(scratch)
            connect.assert_not_called()
        print("PostgreSQL mock: zero Psycopg connections")
    assert not Path(scratch).exists()
    print("PASS temporary database cleanup")
