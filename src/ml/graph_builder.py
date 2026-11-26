from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import networkx as nx
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.logging import get_logger
from src.models.transaction import Transaction

logger = get_logger(__name__)


class TransactionGraphBuilder:
    """Constructs bipartite and entity-network graphs from transaction ledgers."""

    @staticmethod
    def build_from_db(
        session: Session,
        lookback_days: int = 7,
        max_transactions: int = 2000,
    ) -> tuple[nx.DiGraph, dict[str, Any]]:
        """Constructs a directed NetworkX graph of accounts, merchants, and money flows."""
        since = datetime.now(UTC) - timedelta(days=lookback_days)
        stmt = (
            select(Transaction)
            .where(Transaction.occurred_at >= since)
            .order_by(Transaction.occurred_at.desc())
            .limit(max_transactions)
        )
        transactions = session.scalars(stmt).all()

        G = nx.DiGraph()
        account_nodes: set[str] = set()
        merchant_nodes: set[str] = set()

        account_amounts: dict[str, list[float]] = {}
        merchant_amounts: dict[str, list[float]] = {}

        for tx in transactions:
            acc_id = f"acc:{tx.account_id}"
            mch_id = f"mch:{tx.merchant_name}" if tx.merchant_name else "mch:unknown"
            amt = float(tx.amount)

            account_nodes.add(acc_id)
            merchant_nodes.add(mch_id)

            account_amounts.setdefault(acc_id, []).append(amt)
            merchant_amounts.setdefault(mch_id, []).append(amt)

            # Edge from account to merchant
            if G.has_edge(acc_id, mch_id):
                G[acc_id][mch_id]["weight"] += amt
                G[acc_id][mch_id]["tx_count"] += 1
            else:
                G.add_edge(
                    acc_id,
                    mch_id,
                    weight=amt,
                    tx_count=1,
                    last_time=tx.occurred_at.isoformat() if tx.occurred_at else "",
                )

        # Decorate account nodes with aggregate statistics
        for acc in account_nodes:
            amts = account_amounts.get(acc, [0.0])
            G.add_node(
                acc,
                node_type="account",
                tx_count=len(amts),
                total_volume=sum(amts),
                avg_amount=float(np.mean(amts)),
                std_amount=float(np.std(amts)) if len(amts) > 1 else 0.0,
            )

        # Decorate merchant nodes
        for mch in merchant_nodes:
            amts = merchant_amounts.get(mch, [0.0])
            G.add_node(
                mch,
                node_type="merchant",
                tx_count=len(amts),
                total_volume=sum(amts),
                avg_amount=float(np.mean(amts)),
            )

        # Detect cycles / loops (money mule circular routing)
        circular_loops = 0
        try:
            cycles = list(nx.simple_cycles(G))
            circular_loops = len(cycles)
        except Exception:
            circular_loops = 0

        # Degree calculations & hub identification
        in_degrees = dict(G.in_degree())
        out_degrees = dict(G.out_degree())
        high_degree_hubs = []
        for node in G.nodes():
            tot_deg = in_degrees.get(node, 0) + out_degrees.get(node, 0)
            if tot_deg >= 3:
                high_degree_hubs.append(
                    {
                        "node": node,
                        "degree": tot_deg,
                        "type": G.nodes[node].get("node_type", "unknown"),
                        "volume": round(G.nodes[node].get("total_volume", 0.0), 2),
                    }
                )

        high_degree_hubs.sort(key=lambda x: x["degree"], reverse=True)

        stats = {
            "account_nodes": len(account_nodes),
            "merchant_nodes": len(merchant_nodes),
            "total_nodes": G.number_of_nodes(),
            "total_edges": G.number_of_edges(),
            "avg_degree": round((2 * G.number_of_edges() / max(1, G.number_of_nodes())), 2),
            "circular_loops_detected": circular_loops,
            "high_degree_hubs": high_degree_hubs[:5],
        }

        return G, stats

    @staticmethod
    def extract_node_features(G: nx.DiGraph, node_id: str) -> np.ndarray:
        """Extracts standard 6-dimensional feature vector for a graph node."""
        if not G.has_node(node_id):
            return np.zeros(6, dtype=np.float32)

        data = G.nodes[node_id]
        in_deg = float(G.in_degree(node_id))
        out_deg = float(G.out_degree(node_id))
        tx_count = float(data.get("tx_count", 0.0))
        total_vol = float(data.get("total_volume", 0.0))
        avg_amt = float(data.get("avg_amount", 0.0))
        is_acc = 1.0 if data.get("node_type") == "account" else 0.0

        return np.array(
            [in_deg, out_deg, tx_count, np.log1p(total_vol), np.log1p(avg_amt), is_acc],
            dtype=np.float32,
        )
