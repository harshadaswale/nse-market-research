"""Repository for ingestion_logs, validation_events, and quarantined_records."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from nse_platform.common.time_utils import utc_now
from nse_platform.common.types import DatasetType, IngestionStatus
from nse_platform.database.models import IngestionLog, QuarantinedRecord, ValidationEvent
from nse_platform.validation.models import QuarantinedItem, ValidationIssue


class IngestionRepository:
    """Manages ingestion run audit records, validation events, and quarantined rows."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def start_run(
        self,
        *,
        source_name: str,
        dataset_type: DatasetType,
        target_date: date | None = None,
        payload_sha256: str | None = None,
    ) -> uuid.UUID:
        """Insert a new ``STARTED`` ingestion log entry and return its ``run_id``."""
        run = IngestionLog(
            run_id=uuid.uuid4(),
            source_name=source_name,
            dataset_type=dataset_type.value,
            target_date=target_date,
            status=IngestionStatus.STARTED.value,
            started_at_utc=utc_now(),
            payload_sha256=payload_sha256,
        )
        self._session.add(run)
        self._session.flush()
        return run.run_id

    def finish_run(
        self,
        run_id: uuid.UUID,
        *,
        status: IngestionStatus,
        rows_extracted: int,
        rows_loaded: int,
        rows_warned: int,
        rows_quarantined: int,
        error_summary: str | None = None,
    ) -> None:
        """Update an ingestion log row with final status and counts."""
        run = self._session.get(IngestionLog, run_id)
        if run is None:
            return
        run.status = status.value
        run.finished_at_utc = utc_now()
        run.rows_extracted = rows_extracted
        run.rows_loaded = rows_loaded
        run.rows_warned = rows_warned
        run.rows_quarantined = rows_quarantined
        run.error_summary = error_summary

    def record_validation_events(
        self,
        run_id: uuid.UUID,
        issues: Sequence[ValidationIssue],
    ) -> int:
        """Persist validation issues for the given ingestion run."""
        if not issues:
            return 0
        now = utc_now()
        objects = [
            ValidationEvent(
                ingestion_run_id=run_id,
                dataset_type=item.dataset_type.value,
                severity=item.severity.value,
                rule_code=item.rule_code,
                entity_key=item.entity_key,
                message=item.message,
                observed_values=dict(item.observed_values),
                created_at_utc=now,
            )
            for item in issues
        ]
        self._session.add_all(objects)
        return len(objects)

    def record_quarantined_items(
        self,
        run_id: uuid.UUID,
        source_name: str,
        items: Sequence[QuarantinedItem],
    ) -> int:
        """Persist verbatim raw payloads for Critical validation failures."""
        if not items:
            return 0
        now = utc_now()
        objects = [
            QuarantinedRecord(
                ingestion_run_id=run_id,
                dataset_type=item.dataset_type.value,
                source_name=source_name,
                entity_key=item.entity_key,
                rule_codes=list(item.rule_codes),
                raw_payload=dict(item.raw_payload),
                quarantined_at_utc=now,
            )
            for item in items
        ]
        self._session.add_all(objects)
        return len(objects)

    def list_recent_runs(self, *, limit: int = 50) -> list[IngestionLog]:
        """Return most recent ingestion runs for the dashboard and audit scripts."""
        stmt = select(IngestionLog).order_by(desc(IngestionLog.started_at_utc)).limit(limit)
        return list(self._session.scalars(stmt).all())

    def list_validation_events(
        self,
        *,
        severity: str | None = None,
        limit: int = 200,
    ) -> list[ValidationEvent]:
        """Return recent validation events optionally filtered by severity."""
        stmt = select(ValidationEvent).order_by(desc(ValidationEvent.created_at_utc))
        if severity:
            stmt = stmt.where(ValidationEvent.severity == severity.upper())
        return list(self._session.scalars(stmt.limit(limit)).all())

    def list_quarantined_records(self, *, limit: int = 100) -> list[QuarantinedRecord]:
        """Return recent quarantined raw payloads for Data Quality inspection."""
        stmt = (
            select(QuarantinedRecord)
            .order_by(desc(QuarantinedRecord.quarantined_at_utc))
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())
