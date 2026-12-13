"""Two uploads into one package must be able to take register serials at the same time.

Each upload inserts an extraction_runs row first, which takes a FOR KEY SHARE lock on
the packages row (foreign key) that it holds until commit. Allocating the serial with
SELECT ... FOR UPDATE then conflicts with the other upload's key-share lock, and two
uploads wait on each other: "deadlock detected". Needs a real database.
"""

from __future__ import annotations

import os
import threading
import uuid

import psycopg
import pytest

from app.pipeline.ingest import _allocate_serial

DATABASE_URL = os.environ.get("CR_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="CR_TEST_DATABASE_URL not set")


@pytest.fixture()
def committed_package():
    """Committed rows (two connections must see them); removed again afterwards (except documents, see below)."""
    ids = {k: str(uuid.uuid4()) for k in ("contractor", "package", "pv")}
    shas = [uuid.uuid4().hex + uuid.uuid4().hex for _ in range(2)]
    with psycopg.connect(DATABASE_URL, autocommit=True) as c, c.cursor() as cur:
        cur.execute("INSERT INTO contractors (id, name, short_code) VALUES (%s, 'Acme', %s)",
                    (ids["contractor"], f"AC-{ids['contractor'][:8]}"))
        cur.execute("INSERT INTO packages (id, contractor_id, name, contract_no) VALUES (%s, %s, 'P', %s)",
                    (ids["package"], ids["contractor"], f"C-{ids['package'][:8]}"))
        cur.execute("INSERT INTO pipeline_versions (id, ocr_provider, ocr_provider_version, llm_model, "
                    "prompt_sha256, schema_sha256) VALUES (%s, 'f', '1', 'm', %s, %s)",
                    (ids["pv"], "a" * 64, "b" * 64))
        for sha in shas:
            cur.execute("INSERT INTO documents (sha256, byte_size, mime_type, original_filename, storage_uri) "
                        "VALUES (%s, 1, 'application/pdf', 'l.pdf', 'file:///x')", (sha,))
    yield ids, shas
    with psycopg.connect(DATABASE_URL, autocommit=True) as c, c.cursor() as cur:
        cur.execute("DELETE FROM extraction_runs WHERE package_id = %s", (ids["package"],))
        cur.execute("DELETE FROM packages WHERE id = %s", (ids["package"],))
        cur.execute("DELETE FROM contractors WHERE id = %s", (ids["contractor"],))
        # documents rows stay: a trigger forbids deleting originals, by design. Their
        # random hashes can't collide with anything, and this is a test database.
        cur.execute("DELETE FROM pipeline_versions WHERE id = %s", (ids["pv"],))


def test_two_uploads_in_one_package_get_distinct_serials_without_deadlock(committed_package):
    ids, shas = committed_package
    conns = [psycopg.connect(DATABASE_URL, autocommit=False) for _ in shas]
    try:
        for conn, sha in zip(conns, shas):  # each upload's "running" extraction row
            with conn.cursor() as cur:
                cur.execute("INSERT INTO extraction_runs (document_sha256, package_id, pipeline_version_id, "
                            "status) VALUES (%s, %s, %s, 'running')", (sha, ids["package"], ids["pv"]))
        serials: list[int] = []
        errors: list[BaseException] = []

        def take(conn):
            try:
                serials.append(_allocate_serial(conn, ids["package"]))
                conn.commit()
            except BaseException as e:  # noqa: BLE001 - reported by the assertion below
                errors.append(e)
                conn.rollback()

        threads = [threading.Thread(target=take, args=(c,)) for c in conns]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)
        assert not errors, f"allocation failed: {errors!r}"
        assert len(set(serials)) == 2
    finally:
        for c in conns:
            c.rollback()
            c.close()
