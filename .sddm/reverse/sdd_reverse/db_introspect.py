"""db_introspect.py — Live, READ-ONLY stored-procedure introspection adapter.

The ONLY component that touches a live database. It connects, reads routine
definitions from the catalog (every statement passes `readonly_guard`), writes a
model in memory (`reverse_base.py` writes it), then disconnects. It never issues DDL/DML, never
runs the procedures, never logs the password, never persists the connection
string.

Design for testability + zero-dep philosophy:
  - the connection layer (`connect`, `fetch_rows`) lazily imports `pyodbc`
    (opt-in extra `reverse-db`); absent → clear `[REVERSE_DB_UNREACHABLE]`.
  - the analysis + snapshot layer (`build_introspection`, `write_snapshot`) is
    PURE: it takes routine rows (tuples in `ROUTINE_COLUMNS` order) and runs
    fully offline, so the whole pipeline is unit-tested without a database.

Snapshot layout (internal, machine-managed — NOT a user-facing `proc/` dir):
    projets/{base}/.sys/proc-snapshot/{schema}.{name}.sql   # lossless body
    projets/{base}/.sys/db-introspection.json               # metadata + signals, écrit en dernier par reverse_base.py

Evidence (for the FEAT/US anti-hallucination contract) points into the snapshot:
    <!-- evidence: .sys/proc-snapshot/dbo.usp_X.sql:L1-L142 -->

Public API:
    compose_connection_string(cfg, dialect) -> str          # in RAM only
    connect(conn_str)                                        # lazy pyodbc
    fetch_rows(conn, dialect, proc=None) -> list[tuple]
    build_introspection(rows, dialect, *, server, database, lang_cap="high", proc=None) -> dict
    write_snapshot(project_root, introspection) -> dict     # one .sql per routine
    introspect(cfg, project_root, *, proc=None, lang_cap="high") -> dict   # full live flow
    class ReverseDbError(Exception)                          # .error_class
"""

from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from typing import Any

from sdd_reverse.atomic_write_local import atomic_write_text
from sdd_reverse.dialects import ROUTINE_COLUMNS, Dialect
from sdd_reverse.readonly_guard import assert_readonly, assert_session_pragma
from sdd_reverse.sql_body_analyzer import analyze_routine, confidence_signal
from sdd_reverse.sql_dependency_graph import build_dependency_graph

SCHEMA_VERSION = 1
_SNAPSHOT_DIR = "proc-snapshot"


class ReverseDbError(Exception):
    """DB-side failure carrying a `[REVERSE_*]` class for chat/log surfacing."""

    def __init__(self, message: str, error_class: str) -> None:
        super().__init__(message)
        self.error_class = error_class


# --------------------------------------------------------------------------- #
# Connection layer (live — lazy driver)
# --------------------------------------------------------------------------- #

def _odbc_value(value: Any) -> str:
    """Quote an ODBC connection-string value (audit sécurité 2026-11).

    ODBC grammar : a value containing `;`, `{`, `}`, `=` or leading/trailing
    spaces must be wrapped in `{...}` with every `}` doubled. Unescaped, a
    password like `a;Database=master` silently rewrote the connection target
    (attribute injection) and `}` broke the parse.
    """
    s = "" if value is None else str(value)
    if s and not any(c in s for c in ";{}=") and s == s.strip():
        return s
    return "{" + s.replace("}", "}}") + "}"


def _odbc_driver() -> str:
    """Pilote ODBC installé le plus récent ; la version 18 si rien ne répond, pour un message d'erreur clair."""
    try:
        import pyodbc  # type: ignore
        present = pyodbc.drivers()
    except Exception:  # pilote absent : la connexion dira pourquoi
        present = []
    return next((d for d in ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server") if d in present),
                "ODBC Driver 18 for SQL Server")


def _libpq_value(value: Any) -> str:
    """Quote a libpq DSN value : empty / spaces / quotes / backslashes → '…'."""
    s = "" if value is None else str(value)
    if s and not any(c in s for c in " '\\\t\n"):
        return s
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def compose_connection_string(cfg: Any, dialect: Dialect) -> str:
    """Build a connection string in RAM. Never logged, never persisted.

    Values are escaped per driver grammar (ODBC `{…}`, libpq `'…'`) — audit
    2026-11 : an unescaped `;` in a password injected connection attributes.

    Read-only — honest status (audit 2026-11) :
      * PostgreSQL : `set_session(readonly=True)` is enforced BY THE SERVER
        (any write in the session fails) — a real barrier.
      * SQL Server : `ApplicationIntent=ReadOnly` only routes to a readable
        secondary in an Availability Group ; on a standalone instance it
        changes nothing. pyodbc `readonly=True` sets SQL_ATTR_ACCESS_MODE,
        which the Microsoft driver does not enforce. Neither is a barrier.
        The session runs in an explicit transaction that is ROLLED BACK
        before close (see `introspect`), so even a statement slipping past
        the guard would not be committed.
      * Oracle / MySQL : `SET TRANSACTION READ ONLY` /
        `SET SESSION TRANSACTION READ ONLY` — server-enforced while active.
    The real authority is `readonly_guard.assert_readonly` on every statement
    plus a least-privilege login (db_datareader + VIEW DEFINITION).
    """
    port = cfg.port or str(dialect.default_port)
    if dialect.id == "sqlserver":
        # Sans port donné, ne pas l'ajouter : « serveur\\instance » et « (localdb)\\nom » n'écoutent pas sur 1433.
        server = f"{cfg.host},{cfg.port}" if cfg.port else cfg.host
        parts = [
            f"DRIVER={{{_odbc_driver()}}}",
            f"SERVER={_odbc_value(server)}",
            f"DATABASE={_odbc_value(cfg.name)}",
            "Encrypt=yes",
            "TrustServerCertificate=yes",
            "ApplicationIntent=ReadOnly",
            "Connection Timeout=10",
        ]
        if cfg.user:
            parts += [f"UID={_odbc_value(cfg.user)}", f"PWD={_odbc_value(cfg.password)}"]
        else:
            parts.append("Trusted_Connection=yes")
        return ";".join(parts) + ";"
    if dialect.id == "postgresql":
        # libpq DSN (psycopg2/psycopg accept this). connect_timeout fast-fails.
        parts = [
            f"host={_libpq_value(cfg.host)}",
            f"port={_libpq_value(port)}",
            f"dbname={_libpq_value(cfg.name)}",
            "connect_timeout=10",
        ]
        if cfg.user:
            parts.append(f"user={_libpq_value(cfg.user)}")
        if cfg.password:
            parts.append(f"password={_libpq_value(cfg.password)}")
        return " ".join(parts)
    if dialect.id == "oracle":
        # python-oracledb easy-connect: user/password@host:port/service.
        cred = f"{cfg.user}/{cfg.password}@" if cfg.user else ""
        return f"{cred}{cfg.host}:{port}/{cfg.name}"
    if dialect.id == "mysql":
        # Semicolon DSN parsed by _connect_mysql into connector kwargs. That
        # naive parser has no escape syntax : a `;` in a value would split it
        # (attribute injection) → refused explicitly (audit 2026-11).
        for label, v in (("host", cfg.host), ("database", cfg.name),
                         ("user", cfg.user), ("password", cfg.password)):
            if v and ";" in str(v):
                raise ReverseDbError(
                    f"[REVERSE_DB_CONFIG_MISSING] mysql {label} contains ';' "
                    "(unsupported by the DSN parser)",
                    "[REVERSE_DB_CONFIG_MISSING]",
                )
        parts = [f"host={cfg.host}", f"port={port}", f"database={cfg.name}"]
        if cfg.user:
            parts.append(f"user={cfg.user}")
        if cfg.password:
            parts.append(f"password={cfg.password}")
        return ";".join(parts)
    raise ReverseDbError(
        f"[REVERSE_DB_CONFIG_MISSING] no connection builder for dialect {dialect.id!r}",
        "[REVERSE_DB_CONFIG_MISSING]",
    )


def connect(conn_str: str, dialect: Dialect):  # noqa: ANN201 — driver Connection (lazy)
    """Open a read-only connection with the dialect's driver (lazy import)."""
    if dialect.id == "sqlserver":
        return _connect_pyodbc(conn_str)
    if dialect.id == "postgresql":
        return _connect_psycopg(conn_str)
    if dialect.id == "oracle":
        return _connect_oracledb(conn_str)
    if dialect.id == "mysql":
        return _connect_mysql(conn_str)
    raise ReverseDbError(
        f"[REVERSE_DB_CONFIG_MISSING] no driver for dialect {dialect.id!r}",
        "[REVERSE_DB_CONFIG_MISSING]",
    )


def _connect_pyodbc(conn_str: str):  # noqa: ANN202
    try:
        import pyodbc  # type: ignore
    except ImportError as exc:
        raise ReverseDbError(
            "[REVERSE_DB_UNREACHABLE] pyodbc not installed — "
            "`python -m pip install pyodbc psycopg2-binary` (needs ODBC Driver 18)",
            "[REVERSE_DB_UNREACHABLE]",
        ) from exc
    try:
        # autocommit=False : every statement runs inside a driver-opened
        # transaction that `introspect` ROLLS BACK before close (audit
        # 2026-11). `readonly=True` is kept but is NOT enforced by the MS
        # driver — see compose_connection_string docstring.
        conn = pyodbc.connect(conn_str, readonly=True, timeout=10, autocommit=False)
    except pyodbc.Error as exc:  # type: ignore[attr-defined]
        msg = str(exc)
        klass = "[REVERSE_DB_AUTH_FAILED]" if _looks_like_auth(msg) else "[REVERSE_DB_UNREACHABLE]"
        raise ReverseDbError(f"{klass} {msg[:160]}", klass) from exc
    _harden_session(conn, "SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")
    return conn


def _connect_psycopg(conn_str: str):  # noqa: ANN202
    try:
        import psycopg2 as driver  # type: ignore
    except ImportError:
        try:
            import psycopg as driver  # type: ignore
        except ImportError as exc:
            raise ReverseDbError(
                "[REVERSE_DB_UNREACHABLE] psycopg2/psycopg not installed — "
                "`python -m pip install pyodbc psycopg2-binary`",
                "[REVERSE_DB_UNREACHABLE]",
            ) from exc
    try:
        conn = driver.connect(conn_str)
    except Exception as exc:
        msg = str(exc)
        klass = "[REVERSE_DB_AUTH_FAILED]" if _looks_like_auth(msg) else "[REVERSE_DB_UNREACHABLE]"
        raise ReverseDbError(f"{klass} {msg[:160]}", klass) from exc
    # Defence in depth: whole session refuses writes.
    try:
        conn.set_session(readonly=True, autocommit=True)
    except Exception:  # pragma: no cover - best effort
        pass
    return conn


def _connect_oracledb(conn_str: str):  # noqa: ANN202
    try:
        import oracledb  # type: ignore
    except ImportError as exc:
        raise ReverseDbError(
            "[REVERSE_DB_UNREACHABLE] python-oracledb not installed — "
            "`python -m pip install pyodbc psycopg2-binary`",
            "[REVERSE_DB_UNREACHABLE]",
        ) from exc
    try:
        conn = oracledb.connect(conn_str)  # thin mode, no Oracle client needed
    except Exception as exc:  # oracledb.Error hierarchy
        msg = str(exc)
        klass = "[REVERSE_DB_AUTH_FAILED]" if _looks_like_auth(msg) else "[REVERSE_DB_UNREACHABLE]"
        raise ReverseDbError(f"{klass} {msg[:160]}", klass) from exc
    # Defence in depth: read-only transaction for the whole session.
    _harden_session(conn, "SET TRANSACTION READ ONLY")
    return conn


#: kwargs acceptés à la fois par mysql-connector-python et PyMySQL (audit
#: 2026-11-07). Toute autre clé du DSN (ex. `sslmode`, `Encrypt`) faisait
#: lever un TypeError au `connect(**kv)`, classé à tort UNREACHABLE.
_MYSQL_ALLOWED_KWARGS = frozenset({"host", "port", "user", "password", "database", "connect_timeout"})
_MYSQL_KWARG_ALIASES = {"db": "database", "passwd": "password", "username": "user",
                        "server": "host", "connection_timeout": "connect_timeout"}
_MYSQL_INT_KWARGS = ("port", "connect_timeout")


def _connect_mysql(conn_str: str):  # noqa: ANN202
    raw = dict(
        part.split("=", 1) for part in conn_str.split(";") if "=" in part
    )
    kv: dict = {}
    dropped: list[str] = []
    for key, value in raw.items():
        k = key.strip().lower()
        k = _MYSQL_KWARG_ALIASES.get(k, k)
        if k in _MYSQL_ALLOWED_KWARGS:
            kv[k] = value.strip()
        else:
            dropped.append(key.strip())  # nom seul — jamais la valeur
    for k in _MYSQL_INT_KWARGS:
        if k in kv:
            try:
                kv[k] = int(kv[k])
            except ValueError:
                kv.pop(k)
    kv.setdefault("connect_timeout", 10)
    if dropped:
        import sys as _sys
        _sys.stderr.write(
            "WARNING: [REVERSE_DB_CONNECT_FAILED] mysql DSN keys ignored (not accepted "
            f"by the driver): {', '.join(sorted(dropped))}\n"
        )
    driver = None
    try:
        import mysql.connector as driver  # type: ignore
    except ImportError:
        try:
            import pymysql as driver  # type: ignore
        except ImportError as exc:
            raise ReverseDbError(
                "[REVERSE_DB_UNREACHABLE] mysql-connector-python / PyMySQL not installed — "
                "`python -m pip install pyodbc psycopg2-binary`",
                "[REVERSE_DB_UNREACHABLE]",
            ) from exc
    try:
        conn = driver.connect(**kv)
    except TypeError as exc:
        # Signature du driver incompatible (kwarg refusé) : erreur de config,
        # pas de réseau — classée à part, sans jamais logguer de valeur.
        klass = "[REVERSE_DB_CONNECT_FAILED]"
        raise ReverseDbError(
            f"{klass} {driver.__name__}.connect rejected kwargs {sorted(kv)}: {str(exc)[:120]}",
            klass,
        ) from exc
    except Exception as exc:
        msg = str(exc)
        klass = "[REVERSE_DB_AUTH_FAILED]" if _looks_like_auth(msg) else "[REVERSE_DB_UNREACHABLE]"
        raise ReverseDbError(f"{klass} {msg[:160]}", klass) from exc
    # Defence in depth: read-only session (best effort — ignore if unsupported).
    _harden_session(conn, "SET SESSION TRANSACTION READ ONLY")
    return conn


def _harden_session(conn, pragma: str) -> None:
    """Issue one whitelisted session pragma, best effort (N1, audit 2026-08-25).

    Goes through `assert_session_pragma` so NO statement reaches a cursor without
    passing a guard — the invariant `reverse-db-readonly` claims exactly that, and
    these three `SET TRANSACTION ...` calls used to bypass it entirely.
    A pragma the engine rejects (unsupported syntax, insufficient right) is
    non-fatal: the read-only guarantee rests on the guard, not on the pragma.
    Audit 2026-11 : the rejection is no longer swallowed silently — a WARN
    names the pragma and the exception type (never the connection string).
    """
    assert_session_pragma(pragma)
    try:
        conn.cursor().execute(pragma)
    except Exception as exc:  # engine-dependent
        import sys as _sys
        _sys.stderr.write(
            f"WARN [REVERSE_DB_UNREACHABLE] session pragma refused by the engine "
            f"({pragma!r} → {type(exc).__name__}: {str(exc)[:120]}) — read-only "
            f"relies on readonly_guard + least-privilege login only\n"
        )


def _looks_like_auth(msg: str) -> bool:
    m = msg.lower()
    return any(s in m for s in (
        "login failed", "28000", "18456", "permission", "authentication",
        "password authentication failed", "role", "no password supplied",
    ))


def fetch_rows(conn, dialect: Dialect, proc: str | None = None) -> list[tuple]:
    """Run the guarded catalog query and return rows in ROUTINE_COLUMNS order."""
    cur = conn.cursor()
    if proc:
        schema, _, name = proc.rpartition(".")
        sql = dialect.single_routine_sql
        assert_readonly(sql)                 # hard barrier before execution
        cur.execute(sql, (name or proc, schema, schema))
    else:
        sql = dialect.list_routines_sql
        assert_readonly(sql)
        cur.execute(sql)
    rows = [tuple(r) for r in cur.fetchall()]
    cur.close()
    return rows


def fetch_dependency_rows(conn, dialect: Dialect) -> list[tuple]:
    """Run the dialect's OPTIONAL authoritative dependency query (read-only).

    Returns rows in DEPENDENCY_COLUMNS order, or [] if the dialect declares no
    dependency query. The query passes the same hard read-only barrier.
    """
    if not dialect.dependency_query:
        return []
    assert_readonly(dialect.dependency_query)
    cur = conn.cursor()
    cur.execute(dialect.dependency_query)
    rows = [tuple(r) for r in cur.fetchall()]
    cur.close()
    return rows


def fetch_param_rows(conn, dialect: Dialect) -> list[tuple]:
    """Run the dialect's OPTIONAL catalog parameter query (read-only).

    Returns rows in PARAM_ROW order, or [] if the dialect declares no params
    query (its params are already fully recoverable from the body header).
    """
    if not dialect.params_query:
        return []
    assert_readonly(dialect.params_query)
    cur = conn.cursor()
    cur.execute(dialect.params_query)
    rows = [tuple(r) for r in cur.fetchall()]
    cur.close()
    return rows


def _params_by_fq(rows: list[tuple]) -> dict[tuple[str, bool], list[dict[str, Any]]]:
    """Group PARAM_ROW rows into the same `{name, type, output}` shape the
    body-header regex (`sql_body_analyzer._params_from_header`) already
    produces, keyed by lowercased `schema.routine` and « is a function » (MySQL
    admet une procédure et une fonction de même nom), ordinal-ordered.
    """
    from sdd_reverse.dialects.base import PARAM_ROW
    col = {c: i for i, c in enumerate(PARAM_ROW)}
    by_fq: dict[tuple[str, bool], list[tuple[int, dict[str, Any]]]] = {}
    for row in rows:
        fq = f"{row[col['schema']]}.{row[col['routine']]}".lower()
        mode = str(row[col["mode"]] or "").upper()
        by_fq.setdefault((fq, "FUNCTION" in str(row[col["routine_type"]]).upper()), []).append((
            int(row[col["ordinal"]] or 0),
            {
                "name": str(row[col["name"]]),
                "type": str(row[col["type"]] or ""),
                "output": mode in ("OUT", "INOUT"),
            },
        ))
    return {fq: [p for _, p in sorted(entries, key=lambda e: e[0])] for fq, entries in by_fq.items()}


# --------------------------------------------------------------------------- #
# Analysis + snapshot layer (PURE — offline-testable)
# --------------------------------------------------------------------------- #

def regrouper_packages(rows: list[tuple]) -> list[tuple]:
    """Un package Oracle : sa spécification et son corps donnent un seul objet. GET_DDL('PACKAGE') rend parfois déjà les deux."""
    s, n, t, d = (ROUTINE_COLUMNS.index(c) for c in ("schema", "name", "routine_type", "definition"))
    corps = {(r[s], r[n]): r for r in rows if r[t] == "PACKAGE BODY"}
    specs = {(r[s], r[n]) for r in rows if r[t] == "PACKAGE"}
    serre = lambda x: "".join(str(x or "").split())      # noqa: E731
    out = []
    for r in rows:
        b = corps.get((r[s], r[n])) if r[t] == "PACKAGE" else None
        if r[t] == "PACKAGE BODY" and (r[s], r[n]) in specs:
            continue
        if b and serre(b[d]) not in serre(r[d]):
            r = (*r[:d], f"{str(r[d] or '').rstrip()}\n\n{b[d]}", *r[d + 1:])
        elif b and b[d] is None:      # corps illisible : l'objet l'est aussi
            r = (*r[:d], None, *r[d + 1:])
        out.append(r)
    return out


def distinct_names(rows: list[tuple]) -> list[tuple]:
    """Un nom par objet. PostgreSQL admet des fonctions surchargées et un même trigger sur plusieurs tables :
    sans cela, le second écraserait le premier. L'ordre suit la définition, donc il ne change pas d'une lecture à l'autre.
    La casse ne distingue pas deux fichiers sous Windows : elle ne distingue pas deux noms ici."""
    from sdd_reverse.db_context_slice import _safe
    s, n, d = (ROUTINE_COLUMNS.index(c) for c in ("schema", "name", "definition"))
    def cle(r: tuple) -> str:
        return _safe(f"{r[s] or 'dbo'}.{r[n]}").lower()
    rang = {id(r): i for i, r in enumerate(sorted(rows, key=lambda r: (cle(r), str(r[n]), str(r[d] or ""))))}
    pris: set[str] = {cle(r) for r in rows}
    vus: set[str] = set()
    out: dict[int, tuple] = {}
    for r in sorted(rows, key=lambda r: rang[id(r)]):
        if cle(r) in vus:
            i = 2
            while _safe(f"{r[s] or 'dbo'}.{r[n]}__{i}").lower() in pris:
                i += 1
            r2 = (*r[:n], f"{r[n]}__{i}", *r[n + 1:])
            pris.add(cle(r2))
            out[id(r)] = r2
        else:
            vus.add(cle(r))
            out[id(r)] = r
    return [out[id(r)] for r in rows]


def _snapshot_content(body: str) -> str:
    """Exactly the bytes `write_snapshot` will put on disk for this body."""
    return body if body.endswith("\n") else body + "\n"


def body_hash(body: str) -> str:
    """sha256 of the routine body, or '' when there is none (encrypted object).

    Same construction as `build_proc_us._snapshot_hash` (which hashes the
    snapshot file), so the two agree on what "the body changed" means.

    Load-bearing for M2 (audit 2026-08-29): `context_version()` hashes the FACTS,
    and the facts used to describe only the SHAPE of a body — line count,
    parameters, tables, calls, branch count. Editing a threshold inside an
    existing `IF` changed the behaviour of the database without changing any of
    those, so the context version stayed identical and `diff_contexts` reported
    no drift on a routine whose meaning had moved.
    """
    if not body:
        return ""
    digest = hashlib.sha256(_snapshot_content(body).encode("utf-8")).hexdigest()
    return "sha256:" + digest


def _norm_fq(ident: str) -> str:
    if not ident:
        return ""
    return ident.strip().strip("[]`\"").strip().lower()


def attach_catalog_calls(model: dict[str, Any]) -> dict[str, Any]:
    """Project the catalog-sourced object→object edges onto each routine record.

    C2 (audit 2026-08-29). `merge_catalog_dependencies` folds the engine's own
    dependency catalog into `model["dependencyGraph"]` — authoritative data that
    resolves synonyms, renames and cross-schema references the body regex cannot.
    But `plan_waves` orders on the ROUTINE records, not on that graph, so the
    catalog data was collected and then discarded for the one purpose it is best
    at. This projects it back where the planner will see it, as `catalogCalls`.

    Only edges whose BOTH ends are routines in this model are kept: a dependency
    on a table is already covered by `tablesRead`/`tablesWritten` and would add a
    node the wave planner has no business ordering.
    """
    graph = model.get("dependencyGraph") or {}
    by_norm = {_norm_fq(str(p.get("fqName"))): str(p.get("fqName"))
               for p in model.get("procedures") or []}
    per_src: dict[str, set[str]] = {}
    for edge in graph.get("edges") or []:
        if "catalog" not in str(edge.get("source", "")):
            continue
        src, dst = _norm_fq(str(edge.get("from"))), _norm_fq(str(edge.get("to")))
        if src == dst or src not in by_norm or dst not in by_norm:
            continue
        per_src.setdefault(src, set()).add(by_norm[dst])
    for p in model.get("procedures") or []:
        names = sorted(per_src.get(_norm_fq(str(p.get("fqName"))), ()))
        if names:
            p["catalogCalls"] = names
        else:
            p.pop("catalogCalls", None)
    return model


def build_introspection(
    rows: list[tuple],
    dialect: Dialect,
    *,
    server: str,
    database: str,
    lang_cap: str = "high",
    proc: str | None = None,
    param_rows: list[tuple] | None = None,
) -> dict[str, Any]:
    """Turn catalog rows into the introspection model (no secrets, no connection).

    `param_rows` (audit 2026-08-29 m2, optional) — catalog-sourced PARAM_ROW
    rows, used to OVERRIDE the body-header-parsed params for a routine when
    the dialect's own catalog is the only place they are recoverable (e.g.
    MySQL, whose `ROUTINE_DEFINITION` never includes the signature). Absent or
    empty is a no-op: the body-derived `params` stands as before.
    """
    from sdd_reverse.db_context_slice import _safe
    col = {c: i for i, c in enumerate(ROUTINE_COLUMNS)}
    catalog_params = _params_by_fq(param_rows) if param_rows else {}
    rows = distinct_names(regrouper_packages(rows))
    procedures: list[dict[str, Any]] = []
    call_graph: list[dict[str, str]] = []
    encrypted: list[str] = []

    for i, row in enumerate(rows, start=1):
        schema = str(row[col["schema"]] or "dbo")
        name = str(row[col["name"]])
        rtype = str(row[col["routine_type"]] or "")
        definition = row[col["definition"]]
        modified = row[col["modified"]]
        is_enc = bool(row[col["is_encrypted"]]) or definition is None
        body = "" if is_enc else str(definition)
        fq = f"{schema}.{name}"

        signals = analyze_routine(fq, body, dialect.language_id)
        # Catalog params (when the dialect declares a params_query) override
        # the body-header regex BEFORE complexity/confidence scoring, so a
        # MySQL routine with a wide signature is still weighed on real param
        # count instead of the 0 the body text can never reveal.
        fonction = "FUNCTION" in rtype.upper()      # un homonyme a pu recevoir le suffixe __2
        params = catalog_params.get((fq.lower(), fonction)) or catalog_params.get((re.sub(r"__\d+$", "", fq.lower()), fonction))
        if params is not None:
            signals["params"] = params
        else:
            params = signals["params"]
        conf = "low" if is_enc else confidence_signal(signals, lang_cap)
        if is_enc:
            encrypted.append(fq)

        for callee in signals.get("calls", []):
            call_graph.append({"from": fq, "to": callee})

        procedures.append({
            "id": f"SP-{i}",
            "schema": schema,
            "name": name,
            "fqName": fq,
            "routineType": rtype,
            "encrypted": is_enc,
            "lineCount": signals["lineCount"],
            "params": params,
            "tablesRead": signals["tablesRead"],
            "tablesWritten": signals["tablesWritten"],
            # Which statement touched each table. `sql_body_analyzer` has always
            # computed it; it used to be dropped here, which is why the CRUD
            # matrix downstream could only say "written", never C vs U vs D.
            "writeKinds": signals.get("writeKinds", {}),
            "callsProcs": signals["calls"],
            # C1 — keyword-less invocations (PL/SQL `pkg.proc(…)`, scalar
            # functions inside an expression). Kept apart from `callsProcs`
            # because it is a heuristic: consumers resolve it against the real
            # object set and drop what does not match, so it can only add a true
            # edge, never a phantom unresolved callee.
            "callsInferred": signals.get("callsInferred", []),
            "branches": signals["branches"],
            "raises": signals["raises"],
            "hasTransaction": signals["hasTransaction"],
            "hasTryCatch": signals["hasTryCatch"],
            "dynamicSql": signals["dynamicSql"],
            "cursors": signals["cursors"],
            "filtre": signals["filtre"],
            "ddl": signals["ddl"],
            "projection": signals["projection"],
            # M2 — content, not just shape. See `body_hash`.
            "bodyHash": body_hash(body),
            "confidenceEstimate": conf,
            "modified": str(modified) if modified is not None else None,
            # Un nom SQL peut contenir « / », « : » ou « .. » : même nettoyage que pour les packs.
            "snapshotFile": f".sys/{_SNAPSHOT_DIR}/{_safe(fq)}.sql",
            "evidence": f".sys/{_SNAPSHOT_DIR}/{_safe(fq)}.sql:1-{max(1, signals['lineCount'])}",
            "_body": body,           # consumed by write_snapshot, stripped after
        })

    return {
        "schemaVersion": SCHEMA_VERSION,
        "databaseType": dialect.id,
        "languageId": dialect.language_id,
        "server": server,           # host only — never the password/connstring
        "database": database,
        "procFilter": proc,
        "introspectDate": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "procedures": procedures,
        "callGraph": call_graph,
        # P0.2 (2026-07-24) — object↔object dependency graph derived from the
        # body-analysis signals (cross-engine, deterministic). Powers impact
        # analysis + cohesion clustering. Additive; callGraph kept for compat.
        "dependencyGraph": build_dependency_graph(procedures),
        "encryptedProcedures": encrypted,
        "summary": {
            "proceduresCount": len(procedures),
            "encryptedCount": len(encrypted),
        },
    }


def write_snapshot(project_root: str | Path, introspection: dict[str, Any]) -> dict[str, Any]:
    """Écrit un .sql par objet et retire `_body` du modèle. Un objet repris d'une lecture précédente n'a pas de `_body` : son
    fichier est déjà là, il n'est jamais remplacé par du vide."""
    root = Path(project_root).resolve()
    for proc in introspection["procedures"]:
        if "_body" not in proc:
            continue
        body = proc.pop("_body")
        atomic_write_text(root / proc["snapshotFile"], _snapshot_content(body) if body else (
            f"-- [REVERSE_PROC_ENCRYPTED] {proc['fqName']} : "
            f"definition unavailable (WITH ENCRYPTION or VIEW DEFINITION denied).\n"))
    return introspection


def merge_introspection(existing: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Merge a freshly-introspected (single-proc) model into a prior model.

    Incremental workflow: reversing one more procedure of the same object must
    GROW the database snapshot, not overwrite it. Procedures are keyed by
    fqName (new replaces old); SP ids are re-sequenced; call graph + encrypted
    lists are unioned; the summary is recomputed.
    """
    by_fq: dict[str, dict] = {p["fqName"]: p for p in existing.get("procedures", [])}
    for p in new.get("procedures", []):
        by_fq[p["fqName"]] = p          # new wins
    procedures = sorted(by_fq.values(), key=lambda p: p["fqName"].lower())
    for i, p in enumerate(procedures, start=1):
        p["id"] = f"SP-{i}"

    call_graph = {(e["from"], e["to"]) for e in existing.get("callGraph", [])}
    call_graph |= {(e["from"], e["to"]) for e in new.get("callGraph", [])}
    # Un corps redevenu lisible (droit accordé depuis) sort de la liste.
    encrypted = sorted(p["fqName"] for p in procedures if p.get("encrypted"))

    merged = dict(new)               # keep new's databaseType/languageId/server/db
    merged["procedures"] = procedures
    merged["callGraph"] = [{"from": a, "to": b} for a, b in sorted(call_graph)]
    # P0.2 — recompute the dependency graph from the merged object set.
    merged["dependencyGraph"] = build_dependency_graph(procedures)
    merged["encryptedProcedures"] = encrypted
    merged["procFilter"] = None      # the snapshot now spans more than one proc
    merged["summary"] = {
        "proceduresCount": len(procedures),
        "encryptedCount": len(encrypted),
    }
    return merged


def introspect(
    cfg: Any, project_root: str | Path, *, proc: str | None = None, lang_cap: str = "high",
    with_schema: bool = True, obj_filter: Any = None,
) -> dict[str, Any]:
    """Full live flow: connect → guarded fetch → analyse → disconnect. N'écrit rien : l'appelant décide s'il garde cette lecture.
    La structure lue est rendue sous `_schema`, les corps sous `_body`.

    `with_schema` (C1, audit 2026-08-25) additionally reads the LIVE relational
    structure (tables/columns/datatypes/keys/indexes/checks) and the body-less
    catalog objects (jobs, sequences, synonyms, linked servers, user types). Whole-database runs only:
    a single-object run (`--proc`) must not pay for a full catalog sweep, and
    would produce a schema unrelated to the object asked for.
    """
    from sdd_reverse.dialects import get_dialect
    dialect = get_dialect(cfg.db_type)
    conn_str = compose_connection_string(cfg, dialect)
    conn = connect(conn_str, dialect)
    dep_rows: list[tuple] = []
    param_rows: list[tuple] = []
    schema_rows: dict[str, list[tuple]] = {}
    catalog_objects: list[dict[str, Any]] = []
    schema_warnings: list[str] = []
    avertir: list[str] = []
    try:
        rows = regrouper_packages(fetch_rows(conn, dialect, proc=proc))
        # P0.2 catalog augmentation — authoritative object↔object deps, whole-DB
        # only (skipped for a single-proc run). Best-effort: a permission error
        # or unsupported catalog leaves the body-derived graph intact.
        if not proc and dialect.dependency_query:
            try:
                dep_rows = fetch_dependency_rows(conn, dialect)
            except Exception as exc:  # pragma: no cover - best effort
                dep_rows = []
                avertir.append(f"dépendances du catalogue non lues : {str(exc)[:160]}")
        # m2 (audit 2026-08-29) — catalog-sourced params for dialects whose body
        # text never carries the signature (MySQL). Same whole-DB-only, same
        # best-effort discipline as the dependency query above.
        if not proc and dialect.params_query:
            try:
                param_rows = fetch_param_rows(conn, dialect)
            except Exception as exc:  # pragma: no cover - best effort
                param_rows = []
                avertir.append(f"paramètres du catalogue non lus : {str(exc)[:160]}")
        if not proc and with_schema:
            from sdd_reverse import db_schema_live as dsl
            schema_rows, w1 = dsl.fetch_structure(conn, dialect)
            catalog_objects, w2 = dsl.fetch_catalog_objects(conn, dialect)
            schema_warnings = w1 + w2
    finally:
        # Audit 2026-11 : explicit ROLLBACK before close — whatever ran in the
        # session (guarded catalog reads only) is never committed. Required on
        # SQL Server where no connection flag enforces read-only.
        try:
            conn.rollback()
        except Exception:  # pragma: no cover - autocommit drivers / closed conn
            pass
        try:
            conn.close()
        except Exception:  # pragma: no cover
            pass
    if proc and not rows:
        raise ReverseDbError(
            f"[REVERSE_PROC_NOT_FOUND] {proc!r} not found in {cfg.name}",
            "[REVERSE_PROC_NOT_FOUND]",
        )
    # M6 — bound the scope AFTER the fetch, so the guarded SQL stays constant.
    filter_report: dict[str, Any] = {"active": False}
    if obj_filter is not None and getattr(obj_filter, "is_active", False):
        # Les suffixes __2 se décident sur la base entière : sinon une lecture limitée donnerait à une surcharge le nom d'une autre.
        noms = dict(zip(map(id, rows), distinct_names(rows)))
        gardees, filter_report = obj_filter.apply(rows, ROUTINE_COLUMNS)
        rows = [noms[id(r)] for r in gardees]

    model = build_introspection(
        rows, dialect, server=cfg.host, database=cfg.name, lang_cap=lang_cap, proc=proc,
        param_rows=param_rows,
    )
    if filter_report.get("active"):
        model["objectFilter"] = filter_report
    if dep_rows:
        from sdd_reverse.dialects.base import DEPENDENCY_COLUMNS
        from sdd_reverse.sql_dependency_graph import merge_catalog_dependencies
        merge_catalog_dependencies(model["dependencyGraph"], dep_rows, DEPENDENCY_COLUMNS)
        # C2 — project those authoritative edges back onto the routine records,
        # which is the shape `plan_waves` consumes. Without this the catalog was
        # read, guarded, merged into a graph, and then ignored for ordering.
        attach_catalog_calls(model)
    if avertir:
        model["warnings"] = avertir

    # C1 — live structure written alongside, in the SAME contract the static
    # extractor emits, so reverse_synth / reverse-tech-analyst need no change.
    if schema_rows or catalog_objects or schema_warnings:
        from sdd_reverse import db_schema_live as dsl
        model["_schema"] = dsl.build_live_schema(
            schema_rows, catalog_objects,
            project=Path(project_root).name, database=cfg.name,
            db_type=dialect.id, routines=model.get("procedures"),
            warnings=schema_warnings,
        )
    return model
