"""Stage 3-E N+1 regression: bounded SQL metadata pages at 1/20/100 assets."""
from __future__ import annotations


import pytest
from sqlalchemy import event

from app.domain.assets import AssetListQuery
from tests.contract import test_sql_asset_repository as repository
from tests.integration.test_asset_catalog_api import distinct_png


sql_assets = repository.sql_assets


@pytest.mark.parametrize("size", [1, 20, 100])
def test_sqlite_asset_page_queries_constant(sql_assets, size):
    backend, repo, projects = sql_assets
    for i in range(size):
        outcome, _facts = repository.put(repo, projects[0].id, data=distinct_png(i))
        assert outcome.asset_created and outcome.link_created

    statements = []
    def on_query(_conn, _cursor, statement, _params, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(backend.engine, "before_cursor_execute", on_query)
    try:
        for limit in (1, 20, 100):
            statements.clear()
            page = repo.list_assets(AssetListQuery(limit=limit, sort="-created_at"))
            assert page.total == size
            assert len(page.items) == min(size, limit)
            assert len(statements) == 2
            assert all("asset_blobs" not in s and "asset_previews" not in s for s in statements)

            statements.clear()
            page = repo.list_assets(AssetListQuery(
                project_id=projects[0].id, limit=limit, sort="-created_at",
            ))
            assert page.total == size
            assert len(page.items) == min(size, limit)
            assert len(statements) == 3
            assert all("asset_blobs" not in s and "asset_previews" not in s for s in statements)
        print(
            f"[STAGE3 ASSET QUERY BUDGET PASS] sqlite: {size} assets; "
            "global=2, project=3 SELECT statements per page"
        )
    finally:
        event.remove(backend.engine, "before_cursor_execute", on_query)
