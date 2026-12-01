"""Group sources that share an upstream. A group counts as one voice."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from trustchain.core.registry import Registry


def lineage_groups(source_ids: Iterable[str], registry: Registry) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for sid in sorted(source_ids):
        groups[registry.lineage(sid)].append(sid)
    return dict(groups)
