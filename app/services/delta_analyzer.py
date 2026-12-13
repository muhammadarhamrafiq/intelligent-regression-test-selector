from pathlib import Path, PurePosixPath

from git import BadName, InvalidGitRepositoryError, NoSuchPathError, Repo
from git.diff import NULL_TREE

from app.schemas.delta import ChangeType, CommitDelta, FileDelta


class DeltaAnalyzerError(Exception):
    """Base exception for Module 1 Code Delta Analyzer."""


class InvalidRepositoryError(DeltaAnalyzerError):
    """Raised when the given path is not a valid Git repository."""


class CommitNotFoundError(DeltaAnalyzerError):
    """Raised when the requested commit SHA or ref does not exist."""


class CodeDeltaAnalyzer:
    """Module 1: Repository Ingestion & Language-Agnostic Code Delta Analyzer."""

    TEST_DIR_NAMES = frozenset({"test", "tests", "__tests__", "spec", "specs"})
    TEST_FILE_PREFIXES = ("test_",)
    TEST_FILE_SUFFIXES = (
        "_test.py",
        ".test.py",
        ".spec.js",
        ".test.js",
        ".spec.ts",
        ".test.ts",
        "_test.go",
        "test.java",
    )

    def __init__(self, repo_path: str | Path) -> None:
        self.repo_path = Path(repo_path).resolve()
        try:
            self.repo = Repo(self.repo_path)
        except (InvalidGitRepositoryError, NoSuchPathError) as exc:
            raise InvalidRepositoryError(
                f"Path '{self.repo_path}' is not a valid Git repository."
            ) from exc

    @classmethod
    def is_test_file(cls, file_path: str) -> bool:
        """Classify whether a repository-relative path belongs to a test suite."""
        posix_path = PurePosixPath(file_path)
        filename = posix_path.name.lower()
        parent_parts = {part.lower() for part in posix_path.parent.parts}

        if parent_parts & cls.TEST_DIR_NAMES:
            return True
        if filename.startswith(cls.TEST_FILE_PREFIXES):
            return True
        if filename.endswith(cls.TEST_FILE_SUFFIXES):
            return True
        return False

    @staticmethod
    def _parse_change_type(raw_type: str | None) -> ChangeType:
        if not raw_type:
            return ChangeType.MODIFIED
        normalized = raw_type[0].upper()
        try:
            return ChangeType(normalized)
        except ValueError:
            return ChangeType.MODIFIED

    @staticmethod
    def _lookup_file_stats(
        stats_files: dict[str, dict[str, int]],
        b_path: str | None,
        a_path: str | None,
    ) -> dict[str, int]:
        """Resolve line churn even when GitPython formats rename keys with '=>'."""
        for candidate in (b_path, a_path):
            if candidate and candidate in stats_files:
                return stats_files[candidate]

        if a_path and b_path:
            for key, value in stats_files.items():
                if "=>" in key and b_path.split("/")[-1] in key:
                    return value

        return {"insertions": 0, "deletions": 0}

    def analyze_commit(self, commit_sha: str = "HEAD") -> CommitDelta:
        """Extract structured file deltas and churn metrics for a given commit."""
        try:
            commit = self.repo.commit(commit_sha)
        except (BadName, ValueError) as exc:
            raise CommitNotFoundError(
                f"Commit '{commit_sha}' was not found in '{self.repo_path}'."
            ) from exc

        is_root_commit = not commit.parents
        if commit.parents:
            diffs = commit.parents[0].diff(commit, create_patch=False)
        else:
            # Diffing a root commit against NULL_TREE compares commit -> empty tree,
            # so every initial file appears as 'D' unless explicitly mapped to 'A'.
            diffs = commit.diff(NULL_TREE, create_patch=False)

        stats_files = commit.stats.files
        file_deltas: list[FileDelta] = []

        for diff in diffs:
            change_type = (
                ChangeType.ADDED
                if is_root_commit
                else self._parse_change_type(diff.change_type)
            )
            file_path = diff.b_path or diff.a_path
            if not file_path:
                continue

            previous_path = (
                diff.a_path
                if change_type == ChangeType.RENAMED and diff.a_path != file_path
                else None
            )

            stat = self._lookup_file_stats(stats_files, diff.b_path, diff.a_path)
            file_deltas.append(
                FileDelta(
                    file_path=file_path,
                    previous_path=previous_path,
                    change_type=change_type,
                    insertions=stat.get("insertions", 0),
                    deletions=stat.get("deletions", 0),
                    is_test_file=self.is_test_file(file_path),
                )
            )

        author_name = commit.author.name or "Unknown"
        author_email = commit.author.email or ""

        return CommitDelta(
            repo_path=str(self.repo_path),
            commit_hash=commit.hexsha,
            short_hash=self.repo.git.rev_parse(commit.hexsha, short=7),
            author_name=author_name,
            author_email=author_email,
            message=commit.message.strip(),
            changed_files=file_deltas,
        )
