from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class GraphTrainingRequest(BaseModel):
    min_transactions: int = Field(50, ge=10, description="Minimum transactions needed to form graph")
    lookback_days: int = Field(7, ge=1, le=90, description="Days of transaction history to build graph")
    epochs: int = Field(30, ge=5, le=200, description="Training epochs for GraphSAGE")
    learning_rate: float = Field(0.01, gt=0, le=0.1, description="Learning rate for graph optimizer")
    dry_run: bool = Field(False, description="Dry run without persisting model")


class GraphTopologyStats(BaseModel):
    account_nodes: int
    merchant_nodes: int
    total_nodes: int
    total_edges: int
    avg_degree: float
    circular_loops_detected: int
    high_degree_hubs: list[dict[str, str | int | float]]


class GraphTrainingResponse(BaseModel):
    model_version: str
    nodes_count: int
    edges_count: int
    account_coverage: int
    epochs: int
    final_loss: float
    trained_at: datetime
    topology: GraphTopologyStats
    message: str


class GraphModelInfo(BaseModel):
    model_version: str
    is_trained: bool
    nodes_count: int | None = None
    edges_count: int | None = None
    account_coverage: int | None = None
    last_trained_at: datetime | None = None
    topology_summary: dict[str, int | float] | None = None
