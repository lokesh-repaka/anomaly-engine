from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.api.deps import get_db
from src.core.logging import get_logger
from src.schemas.ml_graph import (
    GraphModelInfo,
    GraphTopologyStats,
    GraphTrainingRequest,
    GraphTrainingResponse,
)
from src.services.graph_service import GraphService

logger = get_logger(__name__)

router = APIRouter(prefix="/ml/graph", tags=["Tier 7 - Graph Neural Network"])


@router.post(
    "/train",
    response_model=GraphTrainingResponse,
    status_code=status.HTTP_200_OK,
    summary="Train GraphSAGE Network Model (Tier 7)",
)
def train_graph(
    request: GraphTrainingRequest = GraphTrainingRequest(),
    session: Session = Depends(get_db),
) -> GraphTrainingResponse:
    """Trains a GraphSAGE model on account-merchant connectivity to catch mule accounts and circular routing."""
    logger.info(
        "graph_training_requested", lookback_days=request.lookback_days, epochs=request.epochs
    )
    return GraphService.train(
        session=session,
        min_transactions=request.min_transactions,
        lookback_days=request.lookback_days,
        epochs=request.epochs,
        learning_rate=request.learning_rate,
        dry_run=request.dry_run,
    )


@router.get(
    "/status",
    response_model=GraphModelInfo,
    summary="Get active Graph model status",
)
def get_graph_status() -> GraphModelInfo:
    """Returns training state, node and edge counts, and account coverage."""
    return GraphService.get_model_status()


@router.get(
    "/topology",
    response_model=GraphTopologyStats,
    summary="Get current transaction graph topology and stats",
)
def get_graph_topology(session: Session = Depends(get_db)) -> GraphTopologyStats:
    """Returns summary stats, average node degree, detected circular loops, and high-degree hubs."""
    return GraphService.get_topology_stats(session=session)
