"""Run the focused Stage5 local suite and require every collected case to pass."""
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

TESTS = [
    "backend/tests/integration/test_dataset_statistics.py",
    "backend/tests/unit/test_dataset_statistics.py",
    "backend/tests/integration/test_dataset_publication.py",
    "backend/tests/integration/test_dataset_validation.py",
    "backend/tests/integration/test_dataset_split.py",
    "backend/tests/integration/test_dataset_items.py",
    "backend/tests/unit/test_frozen_initial_migration.py",
    "backend/tests/unit/test_sql_schema_portability.py",
    "backend/tests/contract/test_sql_asset_search_migration.py",
    "backend/tests/integration/test_annotation_migration.py",
    "backend/tests/unit/test_dataset_domain.py",
    "backend/tests/integration/test_dataset_api.py",
    "backend/tests/integration/test_dataset_s3.py",
    "backend/tests/integration/test_annotation_body_limit.py",
    "backend/tests/integration/test_dataset_closeout.py",
    "backend/tests/integration/test_dataset_final_security.py",
    "backend/tests/integration/test_catalog_seed.py"
]


def main():
    with tempfile.TemporaryDirectory(prefix="idm-stage5-local-") as folder:
        report=Path(folder)/"junit.xml"
        code=subprocess.call([sys.executable,"-m","pytest",*TESTS,"-q","--junitxml",str(report)])
        if code or not report.is_file():
            return 1
        cases=list(ET.parse(report).iter("testcase"))
        if len(cases)<105 or any(any(case.find(tag) is not None for tag in ("failure","error","skipped")) for case in cases):
            print("STAGE5 LOCAL FAIL - missing/skipped/failed cases",flush=True)
            return 1
        seed_cases=[case for case in cases if case.get("classname","").split(".")[-1]=="test_catalog_seed"]
        if len(seed_cases)<16 or sum(case.get("name")=="test_cli_seed_preserves_published_dataset_on_current_schema" for case in seed_cases)!=1:
            print("STAGE5 LOCAL FAIL - missing seed recovery coverage",flush=True)
            return 1
        print(f"STAGE5 SEED LOCAL {len(seed_cases)}/{len(seed_cases)} PASS",flush=True)
        for name in ("test_sqlite_stage5_populated_upgrade","test_sqlite_stage5_publish_all_dml_phases",
                     "test_sqlite_stage5_cross_races","test_sqlite_stage5_exact_body_limit","test_sqlite_stage5_security"):
            if sum(case.get("name")==name for case in cases)!=1:
                print("STAGE5 LOCAL FAIL - missing mandatory "+name,flush=True)
                return 1
        print(f"STAGE5 LOCAL {len(cases)}/{len(cases)} PASS",flush=True)
        return 0


if __name__=="__main__":
    raise SystemExit(main())
