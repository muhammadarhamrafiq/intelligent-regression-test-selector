from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis import CommitAnalysis, Repository, TestSelection
from app.schemas.selection import SelectTestsRequest, SelectTestsResponse
from app.services.delta_analyzer import CodeDeltaAnalyzer
from app.services.static_filter import StaticBoundaryFilter


class TestSelectionOrchestrator:
    """
    Module 6: Chains Module 1 + Module 2
    and persists the analysis run to PostgreSQL.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _get_or_create_repository(self, resolved_repo_path: str) -> Repository:
        stmt = select(Repository).where(Repository.repo_path == resolved_repo_path)
        result = await self.db.execute(stmt)
        repo = result.scalar_one_or_none()

        if repo is None:
            repo = Repository(
                repo_path=resolved_repo_path,
                name=Path(resolved_repo_path).name or "repository",
            )
            self.db.add(repo)
            await self.db.flush()

        return repo

    @staticmethod
    def _build_pytest_command(selected_paths: list[str]) -> str:
        if not selected_paths:
            return "# No tests selected"
        return f"pytest {' '.join(selected_paths)}"

    async def run_selection(self, request: SelectTestsRequest) -> SelectTestsResponse:
        # 1. Module 1: Extract Git commit delta & classify files
        analyzer = CodeDeltaAnalyzer(request.repo_path)
        delta = analyzer.analyze_commit(request.commit_sha)

        # 2. Module 2: Prune unrelated tests via directory-distance & stem heuristics
        boundary_filter = StaticBoundaryFilter(
            repo_path=delta.repo_path,
            max_directory_distance=request.max_directory_distance,
        )
        filter_result = boundary_filter.filter_tests(delta)

        # 3. Persistence: Upsert repository & store analysis + per-test decisions
        repo = await self._get_or_create_repository(delta.repo_path)

        analysis = CommitAnalysis(
            repository_id=repo.id,
            commit_hash=delta.commit_hash,
            short_hash=delta.short_hash,
            author_name=delta.author_name,
            commit_message=delta.message,
            changed_files_count=len(delta.changed_files),
            total_discovered_tests=filter_result.total_discovered_tests,
            selected_tests_count=filter_result.selected_count,
            pruned_tests_count=filter_result.pruned_count,
            reduction_percentage=filter_result.reduction_percentage,
            fallback_triggered=filter_result.fallback_triggered,
        )
        self.db.add(analysis)
        await self.db.flush()

        selection_rows: list[TestSelection] = []
        for candidate in filter_result.selected_tests:
            selection_rows.append(
                TestSelection(
                    analysis_id=analysis.id,
                    test_path=candidate.test_path,
                    status="SELECTED",
                    min_directory_distance=candidate.min_directory_distance,
                    matched_source_file=candidate.matched_source_file,
                    stem_match=candidate.stem_match,
                    directly_modified=candidate.directly_modified,
                    selection_reason=candidate.selection_reason,
                )
            )

        for pruned_path in filter_result.pruned_tests:
            selection_rows.append(
                TestSelection(
                    analysis_id=analysis.id,
                    test_path=pruned_path,
                    status="PRUNED",
                    min_directory_distance=999,
                    matched_source_file=None,
                    stem_match=False,
                    directly_modified=False,
                    selection_reason="Outside static module boundary",
                )
            )

        self.db.add_all(selection_rows)
        await self.db.commit()
        await self.db.refresh(analysis)

        selected_paths = [t.test_path for t in filter_result.selected_tests]

        return SelectTestsResponse(
            analysis_id=analysis.id,
            repository_id=repo.id,
            repo_path=delta.repo_path,
            commit_hash=delta.commit_hash,
            short_hash=delta.short_hash,
            author_name=delta.author_name,
            commit_message=delta.message,
            changed_files=delta.changed_files,
            total_discovered_tests=filter_result.total_discovered_tests,
            selected_tests_count=filter_result.selected_count,
            pruned_tests_count=filter_result.pruned_count,
            reduction_percentage=filter_result.reduction_percentage,
            fallback_triggered=filter_result.fallback_triggered,
            selected_tests=filter_result.selected_tests,
            pruned_tests=filter_result.pruned_tests,
            recommended_pytest_command=self._build_pytest_command(selected_paths),
            created_at=analysis.created_at,
        )
