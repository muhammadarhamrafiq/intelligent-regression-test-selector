from pydantic import BaseModel, Field


class TestCandidate(BaseModel):
    test_path: str = Field(
        ..., description="Repository-relative POSIX path of the test file"
    )
    min_directory_distance: int = Field(
        ...,
        ge=0,
        description="Shortest normalized directory tree distance to a changed file",
    )
    matched_source_file: str | None = Field(
        default=None, description="Closest changed file that triggered selection"
    )
    stem_match: bool = Field(
        default=False,
        description="True if test filename stem matches a changed source filename",
    )
    directly_modified: bool = Field(
        default=False,
        description="True if this test file itself was added or modified in the commit",
    )
    selection_reason: str


class StaticFilterResult(BaseModel):
    repo_path: str
    commit_hash: str
    total_discovered_tests: int = Field(..., ge=0)
    selected_tests: list[TestCandidate]
    pruned_tests: list[str]
    fallback_triggered: bool = Field(
        default=False,
        description="True when shared root/config changes"
        " force running the full test suite",
    )

    @property
    def selected_count(self) -> int:
        return len(self.selected_tests)

    @property
    def pruned_count(self) -> int:
        return len(self.pruned_tests)

    @property
    def reduction_percentage(self) -> float:
        if self.total_discovered_tests == 0:
            return 0.0
        return round((self.pruned_count / self.total_discovered_tests) * 100.0, 2)
