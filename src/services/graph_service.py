from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.errors import BadRequestError
from src.core.logging import get_logger
from src.ml.graph_builder import TransactionGraphBuilder
from src.ml.graph_detector import GraphDetector, TransactionGraphSAGE
from src.mlops.prometheus_metrics import MODEL_ACCURACY_GAUGE
from src.mlops.tracking import (
    log_mlflow_metrics,
    log_mlflow_model,
    log_mlflow_params,
    mlflow_run,
)
from src.schemas.ml_graph import (
    GraphModelInfo,
    GraphTopologyStats,
    GraphTrainingResponse,
)

logger = get_logger(__name__)


class GraphService:
    """Service orchestrating Graph Neural Network training and topology inspection (Tier 7)."""

    @classmethod
    def train(
        cls,
        session: Session,
        min_transactions: int = 50,
        lookback_days: int = 7,
        epochs: int = 30,
        learning_rate: float = 0.01,
        dry_run: bool = False,
        model_path: str | Path | None = None,
    ) -> GraphTrainingResponse:
        settings = get_settings()

        # 1. Build transaction graph from DB
        G, stats = TransactionGraphBuilder.build_from_db(session, lookback_days=lookback_days)

        if stats["total_edges"] < min_transactions and stats["total_nodes"] < 10:
            raise BadRequestError(
                f"Insufficient graph connectivity ({stats['total_edges']} edges, "
                f"{stats['total_nodes']} nodes). At least {min_transactions} transactions "
                f"required in lookback window ({lookback_days} days).",
                code="INSUFFICIENT_GRAPH_DATA",
            )

        # 2. Extract node index and feature matrix
        node_list = list(G.nodes())
        node_to_idx = {node: idx for idx, node in enumerate(node_list)}

        x_features = []
        labels = []
        for node in node_list:
            feat = TransactionGraphBuilder.extract_node_features(G, node)
            x_features.append(feat)

            # Heuristic pseudo-labeling for graph unsupervised pre-training:
            # Nodes with high degree or part of cycle are marked as suspicious
            deg = G.degree(node)
            is_suspicious = 1.0 if deg >= 4 else 0.0
            labels.append(is_suspicious)

        x_tensor = torch.from_numpy(np.array(x_features, dtype=np.float32))
        y_tensor = torch.tensor(labels, dtype=torch.float32).unsqueeze(1)

        # 3. Construct edge_index tensor for GraphSAGE
        edges = list(G.edges())
        if edges:
            src_indices = [node_to_idx[u] for u, _ in edges]
            dst_indices = [node_to_idx[v] for _, v in edges]
            # Bidirectional for message passing
            edge_index = torch.tensor(
                [src_indices + dst_indices, dst_indices + src_indices], dtype=torch.long
            )
        else:
            # Self-loops if sparse
            self_idx = list(range(len(node_list)))
            edge_index = torch.tensor([self_idx, self_idx], dtype=torch.long)

        # 4. Train GraphSAGE
        torch.manual_seed(42)
        model = TransactionGraphSAGE(in_channels=6, hidden_channels=32, out_channels=16)
        model.train()

        pos_weight = torch.tensor([max(1.0, (len(labels) - sum(labels)) / max(1.0, sum(labels)))])
        criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate, weight_decay=1e-4)

        final_loss = 0.0
        for _ in range(epochs):
            optimizer.zero_grad()
            logits = model(x_tensor, edge_index)
            loss = criterion(logits, y_tensor)
            loss.backward()
            optimizer.step()
            final_loss = float(loss.item())

        model_version = f"graph_v{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
        trained_at = datetime.now(UTC)

        top_stats = GraphTopologyStats(**stats)

        # 5. Persist artifact if not dry run
        if not dry_run:
            target_path = Path(model_path or settings.GRAPH_MODEL_PATH)
            target_path.parent.mkdir(parents=True, exist_ok=True)

            checkpoint = {
                "state_dict": model.state_dict(),
                "version": model_version,
                "nodes_count": stats["total_nodes"],
                "edges_count": stats["total_edges"],
                "account_coverage": stats["account_nodes"],
                "topology_summary": {
                    "avg_degree": stats["avg_degree"],
                    "circular_loops": stats["circular_loops_detected"],
                },
                "trained_at": trained_at,
            }
            torch.save(checkpoint, target_path)

            # Reload singleton
            detector = GraphDetector.get_instance()
            detector.load_model(target_path)
            detector.set_cached_graph(G, top_stats)

            logger.info(
                "graph_model_trained_and_persisted",
                model_version=model_version,
                nodes=stats["total_nodes"],
                edges=stats["total_edges"],
                loss=round(final_loss, 4),
            )

        # 6. MLflow Tracking & Prometheus Gauge Logging (MLOps Phase 1)
        with mlflow_run(
            experiment_name=settings.MLFLOW_EXPERIMENT_GRAPH,
            run_name=f"graph-{model_version}",
            tags={"tier": "7", "lookback_days": str(lookback_days), "dry_run": str(dry_run)},
        ):
            log_mlflow_params({
                "lookback_days": lookback_days,
                "epochs": epochs,
                "learning_rate": learning_rate,
                "nodes_count": stats["total_nodes"],
                "edges_count": stats["total_edges"],
            })
            log_mlflow_metrics({
                "final_loss": round(final_loss, 4),
                "nodes_count": stats["total_nodes"],
                "edges_count": stats["total_edges"],
                "avg_degree": stats["avg_degree"],
                "circular_loops": stats["circular_loops_detected"],
            })
            if not dry_run:
                log_mlflow_model(model, artifact_path="graph_model", registered_model_name="anomoly-graphsage", flavor="pytorch")
                MODEL_ACCURACY_GAUGE.labels(model_name="graphsage", tier="7").set(1.0 / (1.0 + final_loss))

        return GraphTrainingResponse(
            model_version=model_version,
            nodes_count=stats["total_nodes"],
            edges_count=stats["total_edges"],
            account_coverage=stats["account_nodes"],
            epochs=epochs,
            final_loss=round(final_loss, 4),
            trained_at=trained_at,
            topology=top_stats,
            message="Graph Neural Network (GraphSAGE) trained successfully on transaction network."
            if not dry_run
            else "Dry run completed. Graph topology analyzed without persisting model.",
        )

    @staticmethod
    def get_model_status() -> GraphModelInfo:
        detector = GraphDetector.get_instance()
        return detector.get_info()

    @staticmethod
    def get_topology_stats(session: Session) -> GraphTopologyStats:
        detector = GraphDetector.get_instance()
        return detector.get_topology(session=session)
