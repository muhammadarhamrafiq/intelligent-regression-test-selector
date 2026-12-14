from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.analysis import CommitAnalysis, Repository
from app.schemas.selection import (
    AnalysisSummaryResponse,
    SelectTestsRequest,
    SelectTestsResponse,
)
from app.services.delta_analyzer import CommitNotFoundError, InvalidRepositoryError
from app.services.orchestrator import TestSelectionOrchestrator

router = APIRouter(tags=["Test Selection"])


@router.post(
    "/select-tests",
    response_model=SelectTestsResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Analyze a Git commit and select relevant regression tests",
)
async def select_tests(
    payload: SelectTestsRequest,
    db: AsyncSession = Depends(get_db),
) -> SelectTestsResponse:
    orchestrator = TestSelectionOrchestrator(db)
    try:
        return await orchestrator.run_selection(payload)
    except InvalidRepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except CommitNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/analyses",
    response_model=list[AnalysisSummaryResponse],
    summary="List recent persisted commit test-selection runs",
)
async def list_analyses(
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
) -> list[AnalysisSummaryResponse]:
    stmt = (
        select(CommitAnalysis, Repository.repo_path)
        .join(Repository, CommitAnalysis.repository_id == Repository.id)
        .order_by(desc(CommitAnalysis.id))
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()

    return [
        AnalysisSummaryResponse(
            analysis_id=analysis.id,
            repo_path=repo_path,
            commit_hash=analysis.commit_hash,
            short_hash=analysis.short_hash,
            author_name=analysis.author_name,
            commit_message=analysis.commit_message,
            total_discovered_tests=analysis.total_discovered_tests,
            selected_tests_count=analysis.selected_tests_count,
            pruned_tests_count=analysis.pruned_tests_count,
            reduction_percentage=analysis.reduction_percentage,
            fallback_triggered=analysis.fallback_triggered,
            created_at=analysis.created_at,
        )
        for analysis, repo_path in rows
    ]
