"""Duplicate grouping and storage-reclaim analysis.

Takes the content-hashed file list from :mod:`scan` and groups files
that share an identical digest into duplicate "clusters". Only clusters
with two or more members are duplicates; a cluster represents files with
identical content, of which any one could be kept and the rest removed.

Reclaimable storage is computed as ``(count - 1) * size`` per cluster —
the bytes freed if all but one copy are deleted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from scan import IndexedFile


@dataclass(frozen=True)
class DuplicateCluster:
    """A group of files with identical content.

    Attributes:
        digest: Shared content hash.
        size: Size of each file in the cluster (all equal).
        paths: Relative paths of every member.
    """

    digest: str
    size: int
    paths: tuple[str, ...]

    @property
    def reclaimable(self) -> int:
        """Bytes freed by deleting all but one member of the cluster."""
        return (len(self.paths) - 1) * self.size


@dataclass(frozen=True)
class DuplicateReport:
    """Summary of all duplicate clusters found in a scan.

    Attributes:
        clusters: Every duplicate cluster, largest-reclaimable first.
        reclaimable_bytes: Total bytes that could be reclaimed.
        counted_files: Number of files that are part of at least one
            duplicate cluster.
    """

    clusters: tuple[DuplicateCluster, ...] = field(default_factory=tuple)
    reclaimable_bytes: int = 0

    @property
    def counted_files(self) -> int:
        """Total member count across all clusters."""
        return sum(len(c.paths) for c in self.clusters)


def find_duplicates(files: Iterable[IndexedFile]) -> DuplicateReport:
    """Group content-identical files into duplicate clusters.

    Args:
        files: Content-hashed files from a scan.

    Returns:
        A :class:`DuplicateReport` sorted with the largest potential
        reclaim first.
    """
    buckets: dict[str, list[IndexedFile]] = {}
    for f in files:
        buckets.setdefault(f.digest, []).append(f)

    clusters: list[DuplicateCluster] = []
    for digest, members in buckets.items():
        if len(members) < 2:
            continue
        size = members[0].size
        paths = tuple(sorted(m.rel_path for m in members))
        clusters.append(DuplicateCluster(digest=digest, size=size, paths=paths))

    clusters.sort(key=lambda c: c.reclaimable, reverse=True)
    reclaimable = sum(c.reclaimable for c in clusters)
    return DuplicateReport(clusters=tuple(clusters), reclaimable_bytes=reclaimable)
