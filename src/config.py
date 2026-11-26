from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    # Application Settings
    APP_ENV: Literal["development", "staging", "production", "test"] = "development"
    APP_NAME: str = "AnomalyEngine"
    APP_VERSION: str = "0.5.0"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"
    DEBUG: bool = True

    # Database Settings
    DATABASE_URL: str = Field(
        default="postgresql+psycopg2://anomaly_user:anomaly_pass@localhost:5432/anomaly_db",
        description="SQLAlchemy database connection string",
    )
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_ECHO: bool = False

    # Ingestion Limits
    CSV_MAX_FILE_SIZE_MB: int = 50
    CSV_BATCH_CHUNK_SIZE: int = 500
    JSON_BATCH_MAX_ITEMS: int = 500

    # Rule Engine Settings
    RULE_ENGINE_FAIL_OPEN: bool = True

    # Machine Learning Settings (Tier 3)
    ML_DETECTION_ENABLED: bool = True
    ML_MODEL_PATH: str = "artifacts/models/isolation_forest_v1.joblib"
    ML_CONTAMINATION: float = 0.05
    ML_CRITICAL_THRESHOLD: float = -0.20
    ML_HIGH_THRESHOLD: float = -0.10

    # API Security Settings (NFR-402)
    API_AUTH_ENABLED: bool = False
    API_KEYS: str = "test-api-key-secret,demo-api-key-12345"

    # JWT & RBAC Settings (Cycle 4 Phase 2)
    RBAC_ENABLED: bool = False
    JWT_SECRET_KEY: str = "dev-insecure-jwt-secret-key-change-in-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_MINUTES: int = 60

    # Rate Limiting Settings (NFR-404)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_TRANSACTIONS_PER_MINUTE: int = 60
    RATE_LIMIT_GENERAL_PER_MINUTE: int = 120
    REDIS_ENABLED: bool = False
    REDIS_URL: str = "redis://localhost:6379/0"

    # LLM & Explainability Settings (Cycle 3 / FR-601)
    LLM_PROVIDER: Literal["GROQ", "GEMINI", "OPENAI", "TENSORZERO", "MOCK"] = "GROQ"
    GEMINI_API_KEY: str | None = None
    GOOGLE_AI_STUDIO_API_KEY: str | None = None
    GROQ_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    LLM_MODEL: str = "openai/gpt-oss-120b"
    LLM_TIMEOUT_SECONDS: float = 15.0
    TENSORZERO_CONFIG_FILE: str = "config/tensorzero.toml"

    # Decision Engine (Tier 0 Pre-Filter: mock by default, or opt-in to live/laya)
    JEV_ENABLED: bool = False
    JEV_ENGINE_TYPE: str = "mock"  # "mock" default, "laya", "jev", or "api"
    LAYA_MODEL_NAME: str = "convaiinnovations/laya-decision-base"
    JEV_API_KEY: str | None = None
    JEV_API_URL: str = "https://api.typesafe.ai"
    JEV_TIMEOUT_SECONDS: float = 5.0
    JEV_MODEL_PATH: str | None = None
    JEV_CONFIDENCE_THRESHOLD: float = 0.85

    # Advanced ML Models (Tiers 5, 6, 7, 8 - Batch / Offline by default)
    # Tier 5: Gradient Boosted Trees (XGBoost / LightGBM)
    GBM_DETECTION_ENABLED: bool = False
    GBM_MODEL_PATH: str = "artifacts/models/gbm_v1.joblib"
    GBM_CRITICAL_THRESHOLD: float = 0.92
    GBM_HIGH_THRESHOLD: float = 0.80
    GBM_MEDIUM_THRESHOLD: float = 0.65

    # Tier 6: Variational Autoencoder (PyTorch VAE)
    VAE_DETECTION_ENABLED: bool = False
    VAE_MODEL_PATH: str = "artifacts/models/vae_v1.pt"
    VAE_LATENT_DIM: int = 8

    # Tier 7: Graph Neural Network (GraphSAGE)
    GRAPH_DETECTION_ENABLED: bool = False
    GRAPH_MODEL_PATH: str = "artifacts/models/graph_v1.pt"
    GRAPH_LOOKBACK_DAYS: int = 7
    GRAPH_MIN_TRANSACTIONS: int = 200

    # Tier 8: Time-Series Temporal Convolutional Network (TCN)
    TCN_DETECTION_ENABLED: bool = False
    TCN_MODEL_PATH: str = "artifacts/models/tcn_v1.pt"
    TCN_SEQUENCE_LENGTH: int = 20
    TCN_CRITICAL_THRESHOLD: float = 0.90
    TCN_HIGH_THRESHOLD: float = 0.75

    # MLOps & Observability Settings
    MLFLOW_ENABLED: bool = True
    MLFLOW_TRACKING_URI: str = "http://localhost:5000"
    MLFLOW_EXPERIMENT_FEEDBACK: str = "anomoly-feedback"
    MLFLOW_EXPERIMENT_GBM: str = "anomoly-gbm"
    MLFLOW_EXPERIMENT_VAE: str = "anomoly-vae"
    MLFLOW_EXPERIMENT_GRAPH: str = "anomoly-graph"
    MLFLOW_EXPERIMENT_TCN: str = "anomoly-tcn"
    MLFLOW_EXPERIMENT_ISOLATION_FOREST: str = "anomoly-isolation-forest"
    RETRAIN_FEEDBACK_THRESHOLD: int = 50
    MIN_ACCEPTABLE_ACCURACY: float = 0.75
    SLACK_WEBHOOK_URL: str | None = None
    PROMETHEUS_METRICS_ENABLED: bool = True

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"

    @property
    def is_test(self) -> bool:
        return self.APP_ENV == "test"


@lru_cache
def get_settings() -> Settings:
    """Cached singleton instance of application settings."""
    return Settings()
