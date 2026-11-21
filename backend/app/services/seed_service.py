"""Non-destructive, provider-neutral Stage 2 demo catalog seeding.

A stable namespace plus ownership markers in public catalog fields make repeat
runs safe without adding SQL tables or hidden S3 state. The catalog repository
remains the sole writer. This is intentionally NOT a bulk transaction.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.domain.catalog import normalize_slug
from app.storage.contracts.repositories import CatalogListQuery, CatalogRepository

KINDS = ("domains", "projects", "classes")


@dataclass(frozen=True)
class SeedItem:
    kind: str
    key: str
    value: dict[str, Any]
    parent: str | None = None
    existing_id: Any | None = None


@dataclass(frozen=True)
class SeedPlan:
    namespace: str
    projects_requested: int
    items: tuple[SeedItem, ...]
    conflicts: tuple[str, ...]

    def report(self, provider: str, mode: str) -> dict[str, Any]:
        create = {kind: 0 for kind in KINDS}
        skip = {kind: 0 for kind in KINDS}
        for item in self.items:
            (skip if item.existing_id is not None else create)[item.kind] += 1
        return {
            "status": "conflict" if self.conflicts else "ok",
            "mode": mode,
            "provider": provider,
            "namespace": self.namespace,
            "projects_requested": self.projects_requested,
            "create": create,
            "skip": skip,
            "conflicts": list(self.conflicts[:20]),
            "conflict_count": len(self.conflicts),
            "preview": [
                {"kind": item.kind, "key": item.key}
                for item in self.items if item.existing_id is None
            ][:12],
        }


def _marker(namespace: str, key: str) -> str:
    return f"[idm-seed:v1:{namespace}:{key}]"


def _all_pages(method: Any, *, project_id: Any = None) -> list[Any]:
    rows: list[Any] = []
    while True:
        query = CatalogListQuery(
            limit=100, offset=len(rows),
            sort="code" if project_id is not None else "slug",
            project_id=project_id, include_inactive=True,
        )
        page = method(query)
        rows.extend(page.items)
        if len(rows) >= page.total:
            return rows
        if not page.items:
            raise RuntimeError("Catalog pagination returned an incomplete page")


def _specifications(namespace: str, count: int) -> tuple[list[SeedItem], list[SeedItem], list[SeedItem]]:
    domains = [
        SeedItem("domains", f"{namespace}-weld", {
            "slug": f"{namespace}-weld", "name": "Сварные соединения",
            "description": _marker(namespace, "domain-weld") + " Демонстрационная предметная область",
            "parent_id": None,
        }),
        SeedItem("domains", f"{namespace}-electronics", {
            "slug": f"{namespace}-electronics", "name": "Электронные компоненты",
            "description": _marker(namespace, "domain-electronics") + " Рентгеновский контроль",
            "parent_id": None,
        }),
        SeedItem("domains", f"{namespace}-mechanics", {
            "slug": f"{namespace}-mechanics", "name": "Механические дефекты",
            "description": _marker(namespace, "domain-mechanics") + " Демонстрационная иерархия",
            "parent_id": None,
        }, parent=f"{namespace}-electronics"),
    ]
    projects: list[SeedItem] = []
    classes: list[SeedItem] = []
    code_prefix = namespace.replace("-", "_").upper()
    variants = (
        ("IMAGE", "Контрольный снимок", "image", "#3366CC"),
        ("DEFECT", "Трещина", "object", "#DD3344"),
        ("MIXED", "Объект и изображение", "both", "#33AA77"),
    )
    for index in range(1, count + 1):
        slug = f"{namespace}-project-{index:04d}"
        domain = (None if index % 4 == 0 else
                  f"{namespace}-weld" if index % 2 else f"{namespace}-mechanics")
        projects.append(SeedItem("projects", slug, {
            "slug": slug,
            "name": f"Демонстрационный проект №{index:04d}",
            "description": _marker(namespace, f"project-{index:04d}") +
                           " Пример каталога рентгеновского контроля",
            "domain_id": None,
        }, parent=domain))
        for suffix, name, kind, color in variants:
            code = f"{code_prefix}_{suffix}"
            classes.append(SeedItem("classes", f"{slug}/{code}", {
                "code": code,
                "name": name + " " + _marker(namespace, f"class-{index:04d}-{suffix.lower()}"),
                "kind": kind, "color_hex": color,
            }, parent=slug))
    return domains, projects, classes


def plan_seed(repo: CatalogRepository, namespace: str, projects: int) -> SeedPlan:
    """Read all existing active names and preflight collisions before ANY writes."""
    namespace = normalize_slug(namespace)
    if len(namespace) > 32:
        raise ValueError("namespace must be 32 characters or shorter")
    if not 1 <= projects <= 1000:
        raise ValueError("projects must be between 1 and 1000")

    domains, project_specs, class_specs = _specifications(namespace, projects)
    existing_domains = _all_pages(repo.list_domains)
    existing_projects = _all_pages(repo.list_projects)
    by_domain = {row.slug: row for row in existing_domains}
    by_project = {row.slug: row for row in existing_projects}
    conflicts: list[str] = []
    planned: list[SeedItem] = []

    for specs, by_slug, all_rows in (
        (domains, by_domain, existing_domains),
        (project_specs, by_project, existing_projects),
    ):
        for spec in specs:
            marker = spec.value["description"].split(" ", 1)[0]
            existing = by_slug.get(spec.key)
            owners = [row for row in all_rows if (row.description or "").startswith(marker + " ")]
            if existing is not None:
                if not (existing.description or "").startswith(marker + " "):
                    conflicts.append(f"{spec.kind}:{spec.key} is owned by another record")
                else:
                    planned.append(SeedItem(
                        spec.kind, spec.key, spec.value, spec.parent, existing.id,
                    ))
            elif owners:
                conflicts.append(f"{spec.kind}:{spec.key} has been renamed; manual review required")
            else:
                planned.append(spec)

    specs_by_project: dict[str, list[SeedItem]] = {}
    for spec in class_specs:
        specs_by_project.setdefault(spec.parent, []).append(spec)
    for project_key, specs in specs_by_project.items():
        project = by_project.get(project_key)
        if project is None:
            planned.extend(specs)
            continue
        project_marker = next(p.value["description"].split(" ", 1)[0]
                              for p in project_specs if p.key == project_key)
        if not (project.description or "").startswith(project_marker + " "):
            continue  # Already reported as foreign project.
        existing_classes = _all_pages(repo.list_classes, project_id=project.id)
        by_code = {row.code: row for row in existing_classes}
        for spec in specs:
            marker = spec.value["name"].split(" ")[-1]
            previous = by_code.get(spec.value["code"])
            owners = [row for row in existing_classes if row.name.endswith(" " + marker)]
            if previous is not None:
                if not previous.name.endswith(" " + marker):
                    conflicts.append(f"classes:{spec.key} is owned by another record")
                else:
                    planned.append(SeedItem(
                        spec.kind, spec.key, spec.value, spec.parent, previous.id,
                    ))
            elif owners:
                conflicts.append(f"classes:{spec.key} has been renamed; manual review required")
            else:
                planned.append(spec)
    return SeedPlan(namespace, projects, tuple(planned), tuple(conflicts))


def apply_seed(repo: CatalogRepository, plan: SeedPlan) -> dict[str, int]:
    """Create only missing records after the caller has confirmed the plan.

    SQL operations are individually transactional. S3 mutations use its journal;
    partial seed interruption is resumable, but there is no bulk ACID guarantee.
    """
    if plan.conflicts:
        raise ValueError("Seed plan has collisions; no records were written")
    ids: dict[str, Any] = {}
    created = {kind: 0 for kind in KINDS}
    for item in plan.items:
        if item.existing_id is not None:
            ids[item.key] = item.existing_id
            continue
        values = dict(item.value)
        if item.kind == "domains":
            values["parent_id"] = ids[item.parent] if item.parent else None
            record = repo.create_domain(values)
        elif item.kind == "projects":
            values["domain_id"] = ids[item.parent] if item.parent else None
            record = repo.create_project(values)
        else:
            record = repo.create_class(ids[item.parent], values)
        ids[item.key] = record.id
        created[item.kind] += 1
    return created
