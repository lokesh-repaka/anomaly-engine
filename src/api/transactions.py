from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Header, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.api.deps import get_current_tenant, get_db, get_settings
from src.config import Settings
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.core.errors import BadRequestError
from src.core.idempotency import IdempotencyStore
from src.models.job import JobType
from src.schemas.common import PaginatedResponse, PaginationMeta
from src.schemas.job import JobResponse
from src.schemas.transaction import (
    CSVUploadSummaryResponse,
    TransactionBatchRequest,
    TransactionBatchResponse,
    TransactionCreate,
    TransactionListItem,
    TransactionResponse,
)
from src.services.explanation_service import ExplanationService
from src.services.export_service import ExportService
from src.services.job_service import JobService
from src.services.transaction_service import TransactionService
from src.services.webhook_service import WebhookService

router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.post(
    "",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest single transaction",
    description="Ingests a financial transaction and returns detected anomalies.",
)
def create_transaction(
    payload: TransactionCreate,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    background_tasks: BackgroundTasks,
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.INGESTION_SERVICE)),
    ],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> TransactionResponse:
    """Ingests a single transaction and executes detection rules synchronously.
    
    Supports Idempotency-Key header to avoid duplicate ingestion and alerts on client retries.
    """
    if idempotency_key:
        cached = IdempotencyStore.get_instance().get(idempotency_key, tenant_id)
        if cached is not None:
            return TransactionResponse.model_validate(cached)

    txn, anomalies = TransactionService.create_transaction(
        session=db, payload=payload, tenant_id=tenant_id
    )
    for anomaly in anomalies:
        if anomaly.severity == "CRITICAL":
            background_tasks.add_task(
                ExplanationService.generate_background_explanation,
                anomaly.id,
            )
            background_tasks.add_task(
                WebhookService.dispatch_critical_anomaly,
                anomaly.id,
            )

    resp = TransactionResponse.model_validate(txn)
    if idempotency_key:
        IdempotencyStore.get_instance().set(idempotency_key, tenant_id, resp.model_dump(mode="json"))
    return resp


@router.post(
    "/batch",
    response_model=TransactionBatchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest batch of transactions",
    description="Ingests up to 500 transactions, evaluating detection rules per transaction.",
)
def create_transaction_batch(
    payload: TransactionBatchRequest,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    background_tasks: BackgroundTasks,
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.INGESTION_SERVICE)),
    ],
) -> TransactionBatchResponse:
    """Ingests a JSON batch of transactions atomically."""
    results = TransactionService.create_batch(
        session=db, payloads=payload.transactions, tenant_id=tenant_id
    )
    anomalies_detected = sum(len(anomalies) for _, anomalies in results)
    for _, anomalies in results:
        for anomaly in anomalies:
            if anomaly.severity == "CRITICAL":
                background_tasks.add_task(
                    ExplanationService.generate_background_explanation,
                    anomaly.id,
                )
                background_tasks.add_task(
                    WebhookService.dispatch_critical_anomaly,
                    anomaly.id,
                )
    items = [TransactionResponse.model_validate(txn) for txn, _ in results]

    return TransactionBatchResponse(
        total=len(payload.transactions),
        inserted=len(results),
        anomalies_detected=anomalies_detected,
        items=items,
    )


@router.post(
    "/upload",
    response_model=CSVUploadSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Bulk upload transactions via CSV",
    description="Uploads a CSV file of transactions for bulk ingestion and anomaly evaluation.",
)
async def upload_transactions_csv(
    file: Annotated[UploadFile, File(description="CSV file containing transactions")],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.INGESTION_SERVICE)),
    ],
) -> CSVUploadSummaryResponse:
    """Processes a multipart CSV file upload of transactions."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise BadRequestError("Uploaded file must be a CSV file with .csv extension")

    content = await file.read()
    max_bytes = settings.CSV_MAX_FILE_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise BadRequestError(
            f"File size {len(content)} bytes exceeds limit of {settings.CSV_MAX_FILE_SIZE_MB}MB"
        )

    return TransactionService.process_csv_upload(session=db, content=content, tenant_id=tenant_id)


@router.post(
    "/upload/async",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload transactions CSV asynchronously",
    description=(
        "Accepts bulk CSV, registers an async job, and offloads processing to background tasks."
    ),
)
async def upload_transactions_csv_async(
    file: UploadFile,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    settings: Annotated[Settings, Depends(get_settings)],
    background_tasks: BackgroundTasks,
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.INGESTION_SERVICE)),
    ],
) -> JobResponse:
    """Accepts CSV file and returns 202 Accepted with job tracking metadata."""
    if not file.filename or not file.filename.endswith(".csv"):
        raise BadRequestError("Uploaded file must be a CSV file with .csv extension")

    raw_bytes = await file.read()
    max_bytes = settings.CSV_MAX_FILE_SIZE_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise BadRequestError(
            f"File size {len(raw_bytes)} bytes exceeds limit of {settings.CSV_MAX_FILE_SIZE_MB}MB"
        )

    content = raw_bytes.decode("utf-8", errors="replace")
    job = JobService.create_job(
        session=db,
        job_type=JobType.CSV_UPLOAD,
        tenant_id=tenant_id,
    )
    background_tasks.add_task(
        JobService.run_async_csv_upload,
        job.id,
        tenant_id,
        content,
    )
    return JobResponse.model_validate(job)


@router.get(
    "",
    response_model=PaginatedResponse[TransactionListItem],
    status_code=status.HTTP_200_OK,
    summary="List transactions",
    description="Queries stored transactions with multi-field filtering, sorting, and pagination.",
)
def list_transactions(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(
            require_roles(
                UserRole.ADMIN,
                UserRole.COMPLIANCE_OFFICER,
                UserRole.AUDITOR,
                UserRole.INGESTION_SERVICE,
            )
        ),
    ],
    account_id: Annotated[str | None, Query(description="Filter by account ID")] = None,
    category: Annotated[str | None, Query(description="Filter by category (e.g. Wire Transfer, ACH)")] = None,
    search: Annotated[str | None, Query(description="Search by account, ref, merchant, or category")] = None,
    date_from: Annotated[datetime | None, Query(description="Inclusive start timestamp")] = None,
    date_to: Annotated[datetime | None, Query(description="Inclusive end timestamp")] = None,
    min_amount: Annotated[
        Decimal | None, Query(ge=0, description="Minimum monetary amount")
    ] = None,
    max_amount: Annotated[
        Decimal | None, Query(ge=0, description="Maximum monetary amount")
    ] = None,
    currency: Annotated[
        str | None, Query(min_length=3, max_length=3, description="Currency code")
    ] = None,
    sort_by: Annotated[
        str, Query(pattern="^(occurred_at|amount)$", description="Field to sort by")
    ] = "occurred_at",
    sort_order: Annotated[
        str, Query(pattern="^(asc|desc)$", description="Sort direction")
    ] = "desc",
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> PaginatedResponse[TransactionListItem]:
    """Retrieves paginated transactions matching query filter criteria."""
    items_data, total = TransactionService.list_transactions(
        session=db,
        tenant_id=tenant_id,
        account_id=account_id,
        category=category,
        search=search,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        currency=currency,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )

    items = [TransactionListItem.model_validate(item) for item in items_data]
    pagination = PaginationMeta(
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )

    return PaginatedResponse[TransactionListItem](items=items, pagination=pagination)


@router.get(
    "/export",
    status_code=status.HTTP_200_OK,
    summary="Export transactions dump",
    description="Streams a memory-efficient CSV export of transactions.",
)
def export_transactions(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
    account_id: Annotated[str | None, Query(description="Filter by account ID")] = None,
    category: Annotated[str | None, Query(description="Filter by category")] = None,
    start_date: Annotated[datetime | None, Query(description="Filter by start date")] = None,
    end_date: Annotated[datetime | None, Query(description="Filter by end date")] = None,
    format: Annotated[str, Query(description="Export format (csv)")] = "csv",
) -> StreamingResponse:
    """Streams a CSV export of transactions filtered by criteria."""
    generator = ExportService.stream_transactions_csv(
        session=db,
        tenant_id=tenant_id,
        account_id=account_id,
        category=category,
        start_date=start_date,
        end_date=end_date,
    )
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"transactions_export_{tenant_id}_{timestamp}.csv"
    return StreamingResponse(
        generator,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/{id}",
    response_model=TransactionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get transaction by ID",
    description="Retrieves transaction details including any associated detected anomalies.",
)
def get_transaction(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(
            require_roles(
                UserRole.ADMIN,
                UserRole.COMPLIANCE_OFFICER,
                UserRole.AUDITOR,
                UserRole.INGESTION_SERVICE,
            )
        ),
    ],
) -> TransactionResponse:
    """Retrieves a single transaction by UUID."""
    txn = TransactionService.get_transaction(session=db, transaction_id=id, tenant_id=tenant_id)
    return TransactionResponse.model_validate(txn)
