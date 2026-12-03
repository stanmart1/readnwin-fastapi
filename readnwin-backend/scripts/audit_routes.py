#!/usr/bin/env python3
"""Static route audit for the ReadnWin API.

Checks:
  1. /admin routes that do not depend on an authentication dependency.
  2. Duplicate (path, method) pairs.
  3. Static route segments shadowed by an earlier dynamic segment
     (e.g. DELETE /cart/{item_id} registered before DELETE /cart/clear).

Run from the backend directory:  python scripts/audit_routes.py
Exit code is non-zero when findings exist, so it can gate CI.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.routing import APIRoute  # noqa: E402

AUTH_CALLS = {
    "get_current_user_from_token",
    "get_current_user",
    "get_current_active_user",
    "get_admin_without_active_check",
    "require_permission",
}

# Endpoints that are deliberately public even though they live under /admin.
# Keep this list explicit and small so new admin routes cannot slip through.
PUBLIC_ADMIN_PATHS = {
    "/admin/system-settings/public",
}


def dependency_calls(dependant, seen=None):
    """Recursively collect callables used as dependencies."""
    if seen is None:
        seen = set()
    calls = set()
    for dep in dependant.dependencies:
        call = dep.call
        if call is not None and id(call) not in seen:
            seen.add(id(call))
            name = getattr(call, "__name__", str(call))
            calls.add(name)
            calls |= dependency_calls(dep, seen)
    return calls


def main() -> int:
    from main import app

    routes = [r for r in app.routes if isinstance(r, APIRoute)]
    findings = []

    seen_pairs = defaultdict(list)
    for route in routes:
        for method in route.methods or []:
            seen_pairs[(route.path, method)].append(route.endpoint.__name__)

    for (path, method), endpoints in seen_pairs.items():
        if len(endpoints) > 1:
            findings.append(f"DUPLICATE {method} {path} -> {endpoints}")

    for route in routes:
        calls = dependency_calls(route.dependant)
        if (
            route.path.startswith("/admin")
            and route.path not in PUBLIC_ADMIN_PATHS
            and not (calls & AUTH_CALLS)
        ):
            findings.append(
                f"NO-AUTH {','.join(sorted(route.methods or []))} {route.path} "
                f"({route.endpoint.__module__}.{route.endpoint.__name__})"
            )

    # Detect same-prefix static/dynamic conflicts. Starlette matches in order,
    # so a dynamic segment registered first shadows later static siblings.
    by_prefix = defaultdict(list)
    for index, route in enumerate(routes):
        parts = [p for p in route.path.split("/") if p]
        for method in route.methods or []:
            by_prefix[(method, len(parts))].append((index, route.path, parts))

    for (method, _length), entries in by_prefix.items():
        entries.sort()
        for i, (index_a, path_a, parts_a) in enumerate(entries):
            for index_b, path_b, parts_b in entries[i + 1:]:
                if index_a >= index_b:
                    continue
                if any(p.startswith("{") for p in parts_a) and not any(
                    p.startswith("{") for p in parts_b
                ):
                    # Same shape? compare static positions
                    if len(parts_a) != len(parts_b):
                        continue
                    prefix_match = True
                    for a, b in zip(parts_a, parts_b):
                        if a.startswith("{"):
                            continue
                        if a != b:
                            prefix_match = False
                            break
                    if prefix_match:
                        findings.append(
                            f"SHADOWED {method} {path_b} is matched by earlier "
                            f"{path_a} ({parts_a} vs {parts_b})"
                        )

    if findings:
        print(f"Found {len(findings)} route issue(s):\n")
        for item in findings:
            print(" -", item)
        return 1

    print(f"Route audit passed ({len(routes)} routes checked).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
