from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import networkx as nx
import torch
import torch.nn as nn
try:
    from torch_geometric.nn import SAGEConv
except ImportError:
    class SAGEConv(nn.Module):  # type: ignore[no-redef]
        """Fallback message-passing layer when torch-geometric is not compiled."""
        def __init__(self, in_channels: int, out_channels: int) -> None:
            super().__init__()
            self.lin = nn.Linear(in_channels, out_channels)
        def forward(self, x: torch.Tensor, edge_index: torch.Tensor | None = None) -> torch.Tensor:
            return self.lin(x)

from src.config import get_settings
from src.core.constants import Severity
from src.core.logging import get_logger
from src.ml.graph_builder import TransactionGraphBuilder
from src.models.transaction import Transaction
from src.schemas.ml_graph import GraphModelInfo, GraphTopologyStats

logger = get_logger(__name__)


class TransactionGraphSAGE(nn.Module):
    """2-layer GraphSAGE network for node and entity anomaly classification."""

    def __init__(
        self, in_channels: int = 6, hidden_channels: int = 32, out_channels: int = 16
    ) -> None:
        super().__init__()
        self.conv1 = SAGEConv(in_channels, hidden_channels)
        self.conv2 = SAGEConv(hidden_channels, out_channels)
        self.classifier = nn.Sequential(
            nn.Linear(out_channels, 8),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(8, 1),
        )

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        h = self.conv1(x, edge_index)
        h = torch.relu(h)
        h = self.conv2(h, edge_index)
        h = torch.relu(h)
        out = self.classifier(h)
        return out


@dataclass(frozen=True)
class GraphInferenceResult:
    """Inference output from Graph Neural Network / Network Fraud evaluation (Tier 7)."""

    is_anomaly: bool
    risk_probability: float  # [0.0, 1.0]
    severity: Severity
    model_version: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "risk_probability": round(self.risk_probability, 4),
            "is_anomaly": self.is_anomaly,
            "severity": self.severity.value,
            **self.details,
        }


class GraphDetector:
    """Thread-safe singleton for network fraud and circular payment anomaly scoring (Tier 7)."""

    _instance: GraphDetector | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        settings = get_settings()
        self._model: TransactionGraphSAGE | None = None
        self._version: str = "none"
        self._nodes_count: int | None = None
        self._edges_count: int | None = None
        self._account_coverage: int | None = None
        self._topology_summary: dict[str, int | float] | None = None
        self._last_trained_at: datetime | None = None
        self._cached_graph: nx.DiGraph | None = None
        self._cached_topology: GraphTopologyStats | None = None
        self._threshold_prob: float = 0.70
        self._model_path: str = settings.GRAPH_MODEL_PATH
        self._model_lock: threading.Lock = threading.Lock()
        self._is_loaded: bool = False

    @classmethod
    def get_instance(cls) -> GraphDetector:
        """Retrieves or initializes the process-wide detector singleton."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = cls()
                    instance.load_model()
                    cls._instance = instance
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Resets the singleton instance (for testing)."""
        with cls._lock:
            cls._instance = None

    def load_model(self, model_path: str | Path | None = None) -> bool:
        settings = get_settings()
        target_path = Path(model_path or self._model_path or settings.GRAPH_MODEL_PATH)

        with self._model_lock:
            if not target_path.exists():
                self._model = None
                self._is_loaded = False
                return False

            try:
                checkpoint = torch.load(target_path, map_location="cpu", weights_only=False)
                model = TransactionGraphSAGE(in_channels=6, hidden_channels=32, out_channels=16)
                model.load_state_dict(checkpoint["state_dict"])
                model.eval()

                self._model = model
                self._version = checkpoint.get("version", "v1.0.0")
                self._nodes_count = checkpoint.get("nodes_count")
                self._edges_count = checkpoint.get("edges_count")
                self._account_coverage = checkpoint.get("account_coverage")
                self._topology_summary = checkpoint.get("topology_summary")
                self._last_trained_at = checkpoint.get("trained_at")

                self._is_loaded = True
                logger.info(
                    "graph_model_loaded",
                    model_path=str(target_path),
                    version=self._version,
                    nodes_count=self._nodes_count,
                    edges_count=self._edges_count,
                )
                return True
            except Exception as e:
                logger.warning(
                    "graph_model_load_failed",
                    model_path=str(target_path),
                    error=str(e),
                )
                self._model = None
                self._is_loaded = False
                return False

    @property
    def is_loaded(self) -> bool:
        return self._is_loaded

    def get_info(self) -> GraphModelInfo:
        with self._model_lock:
            return GraphModelInfo(
                model_version=self._version,
                is_trained=self._is_loaded,
                nodes_count=self._nodes_count,
                edges_count=self._edges_count,
                account_coverage=self._account_coverage,
                last_trained_at=self._last_trained_at,
                topology_summary=self._topology_summary,
            )

    def set_cached_graph(self, G: nx.DiGraph, topology: GraphTopologyStats) -> None:
        with self._model_lock:
            self._cached_graph = G
            self._cached_topology = topology

    def get_topology(self, session: Session | None = None) -> GraphTopologyStats:
        with self._model_lock:
            if self._cached_topology is not None:
                return self._cached_topology

        # If not cached yet and session provided, build on the fly
        if session is not None:
            G, stats = TransactionGraphBuilder.build_from_db(session, lookback_days=7)
            top = GraphTopologyStats(**stats)
            self.set_cached_graph(G, top)
            return top

        return GraphTopologyStats(
            account_nodes=0,
            merchant_nodes=0,
            total_nodes=0,
            total_edges=0,
            avg_degree=0.0,
            circular_loops_detected=0,
            high_degree_hubs=[],
        )

    def score(self, transaction: Transaction, session: Session) -> GraphInferenceResult | None:
        """Evaluates whether the transaction participates in graph/network anomalies."""
        if not self._is_loaded or self._model is None:
            return None

        with self._model_lock:
            try:
                acc_id = f"acc:{transaction.account_id}"
                mch_id = (
                    f"mch:{transaction.merchant_name}" if transaction.merchant_name else "mch:unknown"
                )

                G = self._cached_graph
                if G is None:
                    G, stats = TransactionGraphBuilder.build_from_db(session, lookback_days=7)
                    top = GraphTopologyStats(**stats)
                    self._cached_graph = G
                    self._cached_topology = top

                # Check if account or merchant exists in current graph
                has_acc = G.has_node(acc_id)
                has_mch = G.has_node(mch_id)

                # 1. Structural checks
                is_circular = False
                if has_acc and has_mch and G.has_edge(mch_id, acc_id):
                    is_circular = True  # Direct return flow / loop

                # Degree velocity
                acc_deg = G.degree(acc_id) if has_acc else 1

                # 2. GraphSAGE node embedding score
                feat_vec = TransactionGraphBuilder.extract_node_features(G, acc_id)
                x_tensor = torch.from_numpy(feat_vec).float().unsqueeze(0)
                edge_idx = torch.tensor([[0], [0]], dtype=torch.long)  # Self loop for inference

                with torch.no_grad():
                    logit = self._model(x_tensor, edge_idx).item()
                    prob = float(torch.sigmoid(torch.tensor(logit)).item())

                # Boost score if circular loop or extreme hub degree
                if is_circular:
                    prob = max(prob, 0.93)
                elif acc_deg >= 8:
                    prob = max(prob, 0.82)

                is_anomaly = prob >= self._threshold_prob

                if prob >= 0.90:
                    severity = Severity.CRITICAL
                elif prob >= 0.80:
                    severity = Severity.HIGH
                elif prob >= self._threshold_prob:
                    severity = Severity.MEDIUM
                else:
                    severity = Severity.LOW

                network_flags = []
                if is_circular:
                    network_flags.append("CIRCULAR_ROUTING_DETECTED")
                if acc_deg >= 5:
                    network_flags.append(f"HIGH_DEGREE_NODE (degree={acc_deg})")

                return GraphInferenceResult(
                    is_anomaly=is_anomaly,
                    risk_probability=prob,
                    severity=severity,
                    model_version=self._version,
                    details={
                        "risk_probability": round(prob, 4),
                        "decision": "ANOMALY" if is_anomaly else "NORMAL",
                        "account_degree": acc_deg,
                        "is_circular": is_circular,
                        "network_flags": network_flags,
                    },
                )
            except Exception as e:
                logger.error("graph_inference_failed", error=str(e))
                return None
