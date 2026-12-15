# Distribution regression and Windows acceptance

## Portable regression

From a clean checkout with the project development dependencies installed, in Git Bash:

```bash
bash scripts/test_distribution_full.sh --out "../idm-distribution-results"
```

The directory must not exist and must be outside the checkout. Each group runs in a separate bounded process, writes a log, and publishes summary.json. Exit 0 = portable PASS, 1 = group failure, 2 = runner/identity error. Windows acceptance remains NOT_RUN even when every portable group passes.

Failed-only rerun with the same clean Git commit and Python interpreter:

```bash
bash scripts/test_distribution_full.sh --out "../idm-distribution-retry" \
  --failed-only "../idm-distribution-results/summary.json"
```

Previously passing groups are carried forward with their report reference; interrupted or mismatched reports are refused. This option is for diagnostics, not final acceptance; execute a fresh full portable run for release.

## Independent Windows acceptance (not automated by the portable runner)

| Gate | Required evidence |
|---|---|
| W01 | Build verified release ZIP and ISCC Setup; checksums and license inventory |
| W02 | Clean Windows 10/11 x64 without system Python/Node/Git, offline SQLite Setup, Cyrillic/space paths |
| W03 | Reboot, restart Web and Qt, local authentication, representative CRUD/import/export |
| W04 | Local/remote PostgreSQL 17 and SILO with prepared storage, reject unsafe or incompatible profile |
| W05 | Actual ACL, registry, shortcut creation and ownership, no foreign process termination |
| W06 | Real two-release same-schema update, interrupted validation and receipt publication; preserved data |
| W07 | Uninstall via Apps/CMD, busy file retry, unchanged state/backup/external stores |
| W08 | Reinstall from verified SQLite backup into a fresh directory; verify image/annotation/dataset graph |
| W09 | Full existing project regression and Ruff; release artifact identity |

No prior result can be inherited after source changes. GitHub Actions remain disabled until explicitly authorized.
