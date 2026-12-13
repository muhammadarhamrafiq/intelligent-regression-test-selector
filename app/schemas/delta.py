from enum import StrEnum

from pydantic import BaseModel, Field


class ChangeType(StrEnum):
    ADDED = "A"
    MODIFIED = "M"
    DELETED = "D"
    RENAMED = "R"
    COPIED = "C"
    TYPE_CHANGED = "T"


class FileDelta(BaseModel):
    file_path: str = Field(
        ..., description="Repository-relative POSIX path of the file"
    )
    previous_path: str | None = Field(
        default=None, description="Original path before rename, if applicable"
    )
    change_type: ChangeType
    insertions: int = Field(default=0, ge=0)
    deletions: int = Field(default=0, ge=0)
    is_test_file: bool = Field(
        default=False,
        description="True if path matches test file/directory conventions",
    )

    @property
    def total_churn(self) -> int:
        return self.insertions + self.deletions


class CommitDelta(BaseModel):
    repo_path: str
    commit_hash: str
    short_hash: str
    author_name: str
    author_email: str
    message: str
    changed_files: list[FileDelta]

    @property
    def changed_source_files(self) -> list[FileDelta]:
        return [f for f in self.changed_files if not f.is_test_file]

    @property
    def changed_test_files(self) -> list[FileDelta]:
        return [f for f in self.changed_files if f.is_test_file]
