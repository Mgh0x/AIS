"""Engineering Constitution static checker.

Usage: python backend/scripts/constitution_check.py
Exit code 1 on any FAIL rule violation. WARN rules are report-only.

FAIL rules (enforced):
  R1  Layer dependency direction (clean architecture)
  R2  Every ORM table has timestamp columns; data tables also have provenance
  R3  No TODO/FIXME/XXX markers in src
  R4  No bare print() calls in src
  R6  ADR discipline: unique sequential numbers, required sections, indexed
  R7  .env.example SC_ keys map to Settings fields (and vice versa, warn-only)

WARN rules (report-only, tracked as debt):
  W5  Magic numeric literals in domain layer
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "scout"
REPO_ROOT = SRC_ROOT.parents[2]
ADRS_DIR = REPO_ROOT / "DECISIONS"
ENV_EXAMPLE = REPO_ROOT / ".env.example"
CONFIG_FILE = SRC_ROOT / "common" / "config.py"
PACKAGE = "scout"

SYS_TABLES = {"tenants", "users", "user_roles", "audit_events", "provenance_history"}

LAYER_BY_DIR = {
    "shared": {"shared"},
    "common": {"shared"},
    "domain": {"shared", "domain", "common.errors", "common.ids"},
    "application": {"shared", "domain", "application"},
    "features": {"shared", "common", "features"},
    "infrastructure": set(),
    "api": set(),
}

FAILS: list[str] = []
WARNS: list[str] = []


def layer_of(path: Path) -> str | None:
    rel = path.relative_to(SRC_ROOT).parts
    if not rel or rel[0] == "__init__.py":
        return None
    return rel[0]


def module_of(node: ast.Import | ast.ImportFrom) -> str | None:
    if isinstance(node, ast.ImportFrom):
        return node.module or ""
    if node.names:
        return node.names[0].name
    return None


def check_dependencies(path: Path, tree: ast.AST, layer: str) -> None:
    allowed = LAYER_BY_DIR.get(layer)
    if allowed is None:
        return
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        mod = module_of(node)
        if not mod:
            continue
        if mod == PACKAGE:
            for alias in node.names:
                mod = alias.name
                check_one(path, mod, allowed)
            continue
        if mod.startswith(f"{PACKAGE}."):
            check_one(path, mod, allowed)


def check_one(path: Path, mod: str, allowed: set[str]) -> None:
    parts = mod.split(".")
    if len(parts) < 2:
        return
    top = parts[1]
    head = f"{parts[0]}.{parts[1]}"
    if allowed == set():
        return
    if head == "scout.common":
        allowed_members = {"errors", "ids"}
        if len(parts) >= 3 and parts[2] not in allowed_members and "common" not in allowed:
            FAILS.append(
                f"{path}: import '{mod}' violates R1 (layer '{layer_of(path)}' may only "
                f"use common.errors/common.ids)"
            )
        return
    if head not in allowed and top not in allowed:
        FAILS.append(
            f"{path}: import '{mod}' violates R1 (layer '{layer_of(path)}' "
            f"may only import {sorted(allowed)})"
        )


def check_tables(path: Path, tree: ast.AST) -> None:
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        tablename = None
        for stmt in node.body:
            if (
                isinstance(stmt, ast.Assign)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                for target in stmt.targets:
                    if isinstance(target, ast.Name) and target.id == "__tablename__":
                        tablename = stmt.value.value
        if tablename is None:
            continue
        bases = {b.id for b in node.bases if isinstance(b, ast.Name)}
        if "TimestampMixin" not in bases:
            FAILS.append(f"{path}: {node.name} ({tablename}) missing TimestampMixin (R2)")
        if tablename not in SYS_TABLES and "ProvenanceMixin" not in bases:
            FAILS.append(f"{path}: {node.name} ({tablename}) missing ProvenanceMixin (R2)")


MARKER_RE = re.compile(r"\b(TODO|FIXME|XXX)\b")


def check_markers_and_print(path: Path, tree: ast.AST, source: str) -> None:
    for lineno, line in enumerate(source.splitlines(), 1):
        if MARKER_RE.search(line):
            FAILS.append(f"{path}:{lineno}: TODO/FIXME/XXX marker (R3)")
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "print"
        ):
            FAILS.append(f"{path}:{node.lineno}: bare print() call (R4)")


EXEMPT_LITERALS = {0, 1, -1}
NAMED_CONSTANT_CTORS = {"PercentileAnchors", "GameStateWeightSet"}


def check_magic_numbers(path: Path, tree: ast.AST) -> None:
    exempt_ids: set[int] = set()
    for node in ast.walk(tree):
        named_ctr = (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in NAMED_CONSTANT_CTORS
        )
        if named_ctr:
            for child in ast.walk(node):
                exempt_ids.add(id(child))
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    for child in ast.walk(node):
                        exempt_ids.add(id(child))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, (int, float)):
            continue
        if isinstance(node.value, bool):
            continue
        if node.value in EXEMPT_LITERALS:
            continue
        if id(node) in exempt_ids:
            continue
        WARNS.append(f"{path}:{node.lineno}: magic numeric literal {node.value!r} (W5)")


ADR_HEADING_RE = re.compile(r"# ADR-(\d+): (.+)")
ADR_SECTIONS = {"## Status", "## Context", "## Decision", "## Consequences"}

ENV_KEY_RE = re.compile(r"^(SC_[A-Z0-9_]+)=", re.MULTILINE)


def check_env_example_sync() -> None:
    """R7: every SC_ key in .env.example must map to a Settings field."""
    if not ENV_EXAMPLE.exists():
        FAILS.append(f"{ENV_EXAMPLE}: .env.example missing (R7)")
        return
    if not CONFIG_FILE.exists():
        FAILS.append(f"{CONFIG_FILE}: config.py missing (R7)")
        return
    example_keys = {
        m.group(1) for m in ENV_KEY_RE.finditer(ENV_EXAMPLE.read_text(encoding="utf-8"))
    }
    if not example_keys:
        FAILS.append(f"{ENV_EXAMPLE}: no SC_ keys found (R7)")
        return
    tree = ast.parse(CONFIG_FILE.read_text(encoding="utf-8"), filename=str(CONFIG_FILE))
    field_names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                field_names.add(stmt.target.id)
    env_names = {f"SC_{name.upper()}" for name in field_names}
    for key in sorted(example_keys):
        if key not in env_names:
            FAILS.append(f"{ENV_EXAMPLE}: key '{key}' has no Settings field (R7)")
    for name in sorted(field_names):
        if f"SC_{name.upper()}" not in example_keys:
            WARNS.append(f"{CONFIG_FILE}: field '{name}' undocumented in .env.example (R7)")


def check_adr_discipline() -> None:
    if not ADRS_DIR.exists():
        FAILS.append(f"{ADRS_DIR}: DECISIONS directory missing (R6)")
        return
    adr_files = sorted(ADRS_DIR.glob("ADR-*.md"))
    if not adr_files:
        FAILS.append(f"{ADRS_DIR}: no ADR-*.md files (R6)")
        return
    numbers: set[str] = set()
    index_text = (ADRS_DIR / "README.md").read_text(encoding="utf-8")
    for path in adr_files:
        text = path.read_text(encoding="utf-8")
        m = ADR_HEADING_RE.match(text)
        if not m:
            FAILS.append(f"{path}: missing '# ADR-NNN: <title>' heading (R6)")
            continue
        num = m.group(1)
        if num in numbers:
            FAILS.append(f"{path}: duplicate ADR number {num} (R6)")
        numbers.add(num)
        for section in ADR_SECTIONS:
            if section not in text and not (section == "## Status" and "- **Status**" in text):
                FAILS.append(f"{path}: missing '{section}' section (R6)")
        if f"ADR-{num}" not in index_text and f"| {num} |" not in index_text:
            FAILS.append(f"{path}: ADR-{num} not listed in README index (R6)")
    expected = {f"{i:03d}" for i in range(1, 1000)}
    if not numbers.issubset(expected):
        FAILS.append(f"{ADRS_DIR}: ADR numbers outside 001-999 (R6)")


def main() -> int:
    if not SRC_ROOT.exists():
        print(f"ERROR: {SRC_ROOT} not found")
        return 2
    for path in sorted(SRC_ROOT.rglob("*.py")):
        layer = layer_of(path)
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        if layer:
            check_dependencies(path, tree, layer)
        check_tables(path, tree)
        check_markers_and_print(path, tree, source)
        if layer == "domain":
            check_magic_numbers(path, tree)
    check_adr_discipline()
    check_env_example_sync()
    for item in FAILS:
        print(f"FAIL  {item}")
    for item in WARNS:
        print(f"WARN  {item}")
    print(f"\n{len(FAILS)} fail(s), {len(WARNS)} warn(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
