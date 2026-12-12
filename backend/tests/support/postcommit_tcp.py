"""Drop the restore COMMIT acknowledgement on a real, disposable loopback connection."""
from concurrent.futures import ThreadPoolExecutor
from select import select
import socket
from threading import Event
from time import monotonic

import pytest
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.storage.canonical_backup import BackupError
from app.storage.canonical_restore import restore_backup
from app.storage.sql.backend import SQLBackend
from tests.support.stage6_h import compare


def _relay(listener, port, armed, stop):
    # One connection only. Never store credentials, SQL or data rows.
    listener.settimeout(10)
    with listener.accept()[0] as client, socket.create_connection(("127.0.0.1", port), 5) as server:
        client.settimeout(10)
        server.settimeout(10)
        deadline = monotonic() + 120
        while not stop.is_set() and monotonic() < deadline:
            for incoming in select([client, server], [], [], 0.2)[0]:
                if incoming is server and armed.is_set():
                    # PostgreSQL v3 CommandComplete, length includes its own 4 bytes.
                    # Only after the real response is received do we close both sockets.
                    expected = b"C" + (11).to_bytes(4, "big") + b"COMMIT" + bytes(1)
                    reply = bytearray()
                    while len(reply) < len(expected):
                        part = server.recv(len(expected) - len(reply))
                        if not part:
                            raise AssertionError("PostgreSQL closed before COMMIT acknowledgement")
                        reply.extend(part)
                    assert reply == expected, "Missing PostgreSQL COMMIT CommandComplete"
                    client.shutdown(socket.SHUT_RDWR)
                    return True
                data = incoming.recv(65536)
                if not data:
                    return False
                (client if incoming is server else server).sendall(data)
    return False


def verify_postcommit_cut(settings, direct, package):
    url = make_url(settings.database_url)
    assert url.host in ("127.0.0.1", "localhost") and url.database == "idm_stage1_ci"
    assert url.username == "idm_ci" and url.query["options"].startswith("-csearch_path=idm_stage2_")
    with direct.engine.connect() as conn:
        assert conn.dialect.server_version_info[0] == 17
    armed, stop = Event(), Event()
    with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        local = url.set(host="127.0.0.1", port=listener.getsockname()[1]).update_query_dict(
            {"sslmode": "disable", "gssencmode": "disable", "connect_timeout": "5"})
        isolated = SQLBackend(settings.model_copy(update={
            "database_url": local.render_as_string(hide_password=False), "auto_migrate": False}))
        # No injected exception. The event only arms the response cut for this engine.
        event.listen(isolated.engine, "commit", lambda conn: armed.set(), once=True)
        relay = pool.submit(_relay, listener, url.port or 5432, armed, stop)
        try:
            with pytest.raises(DBAPIError) as failure:
                restore_backup(isolated, package, offline_confirmed=True)
            assert relay.result(timeout=12) and armed.is_set()
            assert failure.value.connection_invalidated
        finally:
            stop.set()
            isolated.close()
    # Force a fresh session, independently of the connection which lost the response.
    direct.engine.dispose()
    compare(direct, package)
    with pytest.raises(BackupError, match="TARGET_NOT_EMPTY"):
        restore_backup(direct, package, offline_confirmed=True)
    assert restore_backup(direct, package, offline_confirmed=True, resume=True)["mode"] == "already_restored"
    compare(direct, package)
    print("POSTGRESQL17 TCP POSTCOMMIT VERIFIED", flush=True)
