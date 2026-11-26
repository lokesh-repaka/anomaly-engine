from __future__ import annotations

import json
from src.database import get_db_session
from src.mlops.drift_report import (  # noqa: F401
    EVIDENTLY_AVAILABLE,
    extract_features_dataframe,
    run_drift_analysis,
)

if __name__ == "__main__":
    with get_db_session() as db:
        res = run_drift_analysis(db)
        print(json.dumps(res, indent=2))
