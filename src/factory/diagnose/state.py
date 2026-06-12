"""State for the DIAGNOSE sub-graph.

Self-contained: reviews in, grounded PainClusters out. content_hash makes the run
idempotent (same review set -> same hash -> cacheable, same output).
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..state import DiagnoseConfig, PainCluster


class Review(BaseModel):
    rating: int
    text: str
    date: str = ""


class DiagnoseState(BaseModel):
    source_ref: str = ""
    content_hash: str = ""               # sha256 of the complaint corpus — idempotency key
    reviews: list[Review] = Field(default_factory=list)   # filtered complaints
    # per-segment CONTENT loaded by the caller (taxonomy + hints + thresholds). The nodes
    # are invariant; everything segment-specific is here:
    config: DiagnoseConfig = Field(default_factory=DiagnoseConfig)
    # working state:
    labels: list[list[str]] = Field(default_factory=list) # category ids per review (aligned)
    clusters: list[PainCluster] = Field(default_factory=list)
    coverage: float = 0.0                # share of complaints matched to >=1 category
    refine_count: int = 0
    issues: list[str] = Field(default_factory=list)
