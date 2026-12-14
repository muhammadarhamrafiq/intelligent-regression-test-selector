from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.delta import FileDelta
from app.schemas.static_filter import TestCandidate


class SelectTestsRequest(BaseModel):
    repo_path: str = Field(
        ...,
        description="Local filesystem path to the target Git repository",
        examples=["/tmp/demo-repo"],
    )
    commit_sha: str = Field(
        default="HEAD",
        description="Git commit hash, branch name, or tag to analyze",
    )
    max_directory_distance: int = Field(
        default=1,
        ge=0,
        le=10,
        description="Maximum normalized directory tree"
        " distance for static boundary inclusion",
    )


class SelectTestsResponse(BaseModel):
    analysis_id: int
    repository_id: int
    repo_path: str
    commit_hash: str
    short_hash: str
    author_name: str
    commit_message: str
    changed_files: list[FileDelta]
    total_discovered_tests: int
    selected_tests_count: int
    pruned_tests_count: int
    reduction_percentage: float
    fallback_triggered: bool
    selected_tests: list[TestCandidate]
    pruned_tests: list[str]
    recommended_pytest_command: str
    created_at: datetime


class AnalysisSummaryResponse(BaseModel):
    analysis_id: int
    repo_path: str
    commit_hash: str
    short_hash: str
    author_name: str
    commit_message: str
    total_discovered_tests: int
    selected_tests_count: int
    pruned_tests_count: int
    reduction_percentage: float
    fallback_triggered: bool
    created_at: datetime
