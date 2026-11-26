from __future__ import annotations

import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingClassifier

from src.core.constants import Severity
from src.main import create_app
from src.ml.gbm_detector import GBMDetector
from src.ml.graph_detector import TransactionGraphSAGE
from src.ml.sequence_builder import SEQUENCE_FEATURE_NAMES
from src.ml.tcn_detector import TCNAnomalyDetector
from src.ml.vae_detector import TransactionVAE, VAEDetector
from src.schemas.features import FEATURE_NAMES


@pytest.fixture
def client():
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_gbm_detector_scoring():
    """Verify GBM detector scores and maps probability to severity correctly."""
    detector = GBMDetector()

    # Train a quick dummy model
    X_dummy = np.random.randn(20, len(FEATURE_NAMES))
    y_dummy = np.array([0] * 10 + [1] * 10)
    clf = HistGradientBoostingClassifier(random_state=42)
    clf.fit(X_dummy, y_dummy)

    detector.set_model_artifact(
        model=clf,
        version="test_gbm_v1",
        model_type="hist_gradient_boosting",
        samples_count=20,
        feature_importances={FEATURE_NAMES[0]: 0.5, FEATURE_NAMES[1]: 0.3},
    )

    assert detector.is_loaded is True
    info = detector.get_info()
    assert info.model_version == "test_gbm_v1"
    assert info.model_type == "hist_gradient_boosting"

    # Score vector
    res = detector.score(X_dummy[0])
    assert res is not None
    assert 0.0 <= res.risk_probability <= 1.0
    assert isinstance(res.severity, Severity)
    assert res.model_version == "test_gbm_v1"

    # Feature importances
    importances = detector.get_feature_importances()
    assert len(importances) == 2
    assert importances[0].feature == FEATURE_NAMES[0]
    assert importances[0].rank == 1


def test_vae_architecture_and_reconstruction():
    """Verify PyTorch VAE encoder-decoder forward pass and reconstruction."""
    input_dim = len(FEATURE_NAMES)
    latent_dim = 4
    vae = TransactionVAE(input_dim=input_dim, latent_dim=latent_dim)
    vae.eval()

    batch_x = torch.randn(5, input_dim)
    with torch.no_grad():
        recon_x, mu, logvar = vae(batch_x)

    assert recon_x.shape == (5, input_dim)
    assert mu.shape == (5, latent_dim)
    assert logvar.shape == (5, latent_dim)


def test_vae_detector_thresholding(tmp_path):
    """Verify VAE detector evaluates reconstruction error against percentiles."""
    detector = VAEDetector()
    input_dim = len(FEATURE_NAMES)
    vae = TransactionVAE(input_dim=input_dim, latent_dim=4)

    # Save to temp checkpoint
    ckpt_path = tmp_path / "test_vae.pt"
    torch.save(
        {
            "state_dict": vae.state_dict(),
            "scaler": None,
            "version": "test_vae_v1",
            "latent_dim": 4,
            "samples_count": 50,
            "thresholds": {"p95": 0.5, "p97": 1.0, "p99": 2.0},
            "final_loss": 0.12,
            "trained_at": None,
        },
        ckpt_path,
    )

    loaded = detector.load_model(ckpt_path)
    assert loaded is True
    assert detector.is_loaded is True

    # Test scoring with vector
    dummy_vec = [1.0] * input_dim
    res = detector.score(dummy_vec)
    assert res is not None
    assert res.reconstruction_error >= 0.0
    assert isinstance(res.is_anomaly, bool)


def test_graph_sage_forward():
    """Verify GraphSAGE message passing and forward classification."""
    in_channels = 6
    sage = TransactionGraphSAGE(in_channels=in_channels, hidden_channels=16, out_channels=8)
    sage.eval()

    num_nodes = 4
    x = torch.randn(num_nodes, in_channels)
    # Simple edge index: 0->1, 1->2, 2->3, 3->0 (cycle)
    edge_index = torch.tensor([[0, 1, 2, 3], [1, 2, 3, 0]], dtype=torch.long)

    with torch.no_grad():
        logits = sage(x, edge_index)

    assert logits.shape == (num_nodes, 1)
    probs = torch.sigmoid(logits)
    assert (probs >= 0.0).all() and (probs <= 1.0).all()


def test_tcn_dilated_convolutions():
    """Verify TCN causal 1D convolution over rolling sequence."""
    in_features = len(SEQUENCE_FEATURE_NAMES)
    seq_len = 10
    batch_size = 3

    tcn = TCNAnomalyDetector(in_features=in_features, num_channels=[16, 16])
    tcn.eval()

    x = torch.randn(batch_size, seq_len, in_features)
    with torch.no_grad():
        logits = tcn(x)

    assert logits.shape == (batch_size, 1)
    probs = torch.sigmoid(logits)
    assert (probs >= 0.0).all() and (probs <= 1.0).all()


def test_advanced_ml_status_endpoints(client):
    """Verify GET endpoints for all 4 new tiers respond 200 OK with correct schemas."""
    # GBM status
    gbm_resp = client.get("/api/v1/ml/gbm/status")
    assert gbm_resp.status_code == 200
    gbm_data = gbm_resp.json()
    assert "model_version" in gbm_data
    assert "is_trained" in gbm_data

    # VAE status
    vae_resp = client.get("/api/v1/ml/vae/status")
    assert vae_resp.status_code == 200
    vae_data = vae_resp.json()
    assert "model_version" in vae_data

    # Graph status & topology
    graph_resp = client.get("/api/v1/ml/graph/status")
    assert graph_resp.status_code == 200
    top_resp = client.get("/api/v1/ml/graph/topology")
    assert top_resp.status_code == 200
    assert "total_nodes" in top_resp.json()

    # TCN status
    tcn_resp = client.get("/api/v1/ml/tcn/status")
    assert tcn_resp.status_code == 200
    tcn_data = tcn_resp.json()
    assert "model_version" in tcn_data
