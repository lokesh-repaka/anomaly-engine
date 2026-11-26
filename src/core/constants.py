from enum import StrEnum


class AppEnv(StrEnum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TEST = "test"


class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RuleType(StrEnum):
    THRESHOLD = "THRESHOLD"
    DUPLICATE = "DUPLICATE"
    FREQUENCY = "FREQUENCY"
    STATISTICAL = "STATISTICAL"
    CONTRACT = "CONTRACT"


class ClauseType(StrEnum):
    MAX_AMOUNT = "MAX_AMOUNT"
    MAX_UNIT_PRICE = "MAX_UNIT_PRICE"
    DISCOUNT_RATE = "DISCOUNT_RATE"
    MAX_QUANTITY = "MAX_QUANTITY"


class AnomalyStatus(StrEnum):
    OPEN = "OPEN"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"


class DetectionMethod(StrEnum):
    RULE = "RULE"
    STATISTICAL = "STATISTICAL"
    ML = "ML"
    CONTRACT = "CONTRACT"
    SUPERVISED_FEEDBACK = "SUPERVISED_FEEDBACK"
    GBM = "GBM"
    VAE = "VAE"
    GRAPH = "GRAPH"
    TCN = "TCN"
    JEV = "JEV"


class FeedbackDecision(StrEnum):
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"


class UserRole(StrEnum):
    ADMIN = "ADMIN"
    COMPLIANCE_OFFICER = "COMPLIANCE_OFFICER"
    AUDITOR = "AUDITOR"
    INGESTION_SERVICE = "INGESTION_SERVICE"


DEFAULT_TENANT_ID: str = "default-tenant"
