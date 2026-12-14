import os
from pathlib import Path, PurePosixPath

from app.schemas.delta import ChangeType, CommitDelta
from app.schemas.static_filter import StaticFilterResult, TestCandidate
from app.services.delta_analyzer import CodeDeltaAnalyzer


class StaticBoundaryFilter:
    """
    Module 2: Heuristic Static Boundary Filter
    using directory-distance and stem affinity.
    """

    IGNORED_DIRS = frozenset(
        {
            ".git",
            ".venv",
            "venv",
            "env",
            "__pycache__",
            ".pytest_cache",
            ".ruff_cache",
            ".mypy_cache",
            "node_modules",
            "dist",
            "build",
            ".idea",
            ".vscode",
        }
    )

    # Top-level container folders stripped so app/x/y.py aligns with tests/x/test_y.py
    ROOT_PREFIXES = frozenset(
        {"src", "app", "lib", "pkg", "test", "tests", "__tests__", "spec"}
    )

    # Changes to these shared files can affect the entire suite -> trigger full fallback
    GLOBAL_TRIGGER_FILES = frozenset(
        {
            "pyproject.toml",
            "requirements.txt",
            "setup.py",
            "setup.cfg",
            "conftest.py",
            "pytest.ini",
            "tox.ini",
            "package.json",
            "tsconfig.json",
        }
    )

    def __init__(self, repo_path: str | Path, max_directory_distance: int = 1) -> None:
        self.repo_path = Path(repo_path).resolve()
        self.max_directory_distance = max_directory_distance

    def discover_tests(self) -> list[str]:
        """
        Walk the repository and return sorted
        POSIX paths of all discovered test files.
        """
        discovered: list[str] = []

        for root, dirs, files in os.walk(self.repo_path):
            # Prune ignored directories in-place so os.walk skips them
            dirs[:] = [
                d for d in dirs if d not in self.IGNORED_DIRS and not d.startswith(".")
            ]

            rel_root = Path(root).relative_to(self.repo_path)
            for filename in files:
                rel_path = (rel_root / filename).as_posix()
                if CodeDeltaAnalyzer.is_test_file(rel_path):
                    discovered.append(rel_path)

        return sorted(discovered)

    @classmethod
    def _normalize_dir_parts(cls, file_path: str) -> tuple[str, ...]:
        """
        Strip leading app/src/tests root
        folders to compare logical module boundaries.
        """
        parts = list(PurePosixPath(file_path).parent.parts)
        while parts and parts[0].lower() in cls.ROOT_PREFIXES:
            parts.pop(0)
        return tuple(p.lower() for p in parts)

    @staticmethod
    def _extract_stem(file_path: str) -> str:
        """
        Normalize file stems so 'test_invoice.py'
        and 'invoice_test.py' match 'invoice'.
        """
        stem = PurePosixPath(file_path).stem.lower()
        for prefix in ("test_",):
            if stem.startswith(prefix):
                stem = stem[len(prefix) :]
        for suffix in ("_test", ".test", ".spec", "test"):
            if stem.endswith(suffix) and len(stem) > len(suffix):
                stem = stem[: -len(suffix)]
        return stem

    @classmethod
    def compute_directory_distance(cls, source_path: str, test_path: str) -> int:
        """
        Compute tree distance between normalized directory
        paths via Lowest Common Ancestor.
        """
        src_parts = cls._normalize_dir_parts(source_path)
        tst_parts = cls._normalize_dir_parts(test_path)

        common_len = 0
        for s_part, t_part in zip(src_parts, tst_parts):
            if s_part == t_part:
                common_len += 1
            else:
                break

        return (len(src_parts) - common_len) + (len(tst_parts) - common_len)

    def _has_global_config_change(self, delta: CommitDelta) -> bool:
        for file_delta in delta.changed_files:
            filename = PurePosixPath(file_delta.file_path).name.lower()
            if filename in self.GLOBAL_TRIGGER_FILES:
                return True
        return False

    def filter_tests(self, delta: CommitDelta) -> StaticFilterResult:
        """Select candidate tests structurally correlated with the commit delta."""
        all_tests = self.discover_tests()
        if not all_tests:
            return StaticFilterResult(
                repo_path=str(self.repo_path),
                commit_hash=delta.commit_hash,
                total_discovered_tests=0,
                selected_tests=[],
                pruned_tests=[],
                fallback_triggered=False,
            )

        modified_test_paths = {
            f.file_path
            for f in delta.changed_test_files
            if f.change_type != ChangeType.DELETED
        }
        changed_sources = delta.changed_source_files

        # Safety net: shared root/config changes require full regression coverage
        if self._has_global_config_change(delta):
            candidates = [
                TestCandidate(
                    test_path=t_path,
                    min_directory_distance=0,
                    matched_source_file=None,
                    stem_match=False,
                    directly_modified=(t_path in modified_test_paths),
                    selection_reason="Global configuration or conftest change fallback",
                )
                for t_path in all_tests
            ]
            return StaticFilterResult(
                repo_path=str(self.repo_path),
                commit_hash=delta.commit_hash,
                total_discovered_tests=len(all_tests),
                selected_tests=candidates,
                pruned_tests=[],
                fallback_triggered=True,
            )

        selected: list[TestCandidate] = []
        pruned: list[str] = []

        for test_path in all_tests:
            is_directly_modified = test_path in modified_test_paths
            test_stem = self._extract_stem(test_path)

            best_distance = 999
            closest_source: str | None = None
            has_stem_match = False

            for src in changed_sources:
                dist = self.compute_directory_distance(src.file_path, test_path)
                stem_matched = bool(test_stem) and (
                    test_stem == self._extract_stem(src.file_path)
                )
                if dist < best_distance or (dist == best_distance and stem_matched):
                    best_distance = dist
                    closest_source = src.file_path
                if stem_matched:
                    has_stem_match = True

            if not changed_sources:
                best_distance = 0

            if is_directly_modified:
                selected.append(
                    TestCandidate(
                        test_path=test_path,
                        min_directory_distance=0,
                        matched_source_file=closest_source,
                        stem_match=has_stem_match,
                        directly_modified=True,
                        selection_reason="Test file directly added"
                        " or modified in commit",
                    )
                )
            elif changed_sources and (
                best_distance <= self.max_directory_distance or has_stem_match
            ):
                reason = (
                    f"Exact module stem match with '{closest_source}'"
                    if has_stem_match
                    else f"Within directory distance {best_distance}"
                    f" of '{closest_source}'"
                )
                selected.append(
                    TestCandidate(
                        test_path=test_path,
                        min_directory_distance=best_distance,
                        matched_source_file=closest_source,
                        stem_match=has_stem_match,
                        directly_modified=False,
                        selection_reason=reason,
                    )
                )
            else:
                pruned.append(test_path)

        if changed_sources and not selected:
            candidates = [
                TestCandidate(
                    test_path=t_path,
                    min_directory_distance=999,
                    matched_source_file=changed_sources[0].file_path,
                    stem_match=False,
                    directly_modified=False,
                    selection_reason="Zero static matches found; safe"
                    " full-suite fallback",
                )
                for t_path in all_tests
            ]
            return StaticFilterResult(
                repo_path=str(self.repo_path),
                commit_hash=delta.commit_hash,
                total_discovered_tests=len(all_tests),
                selected_tests=candidates,
                pruned_tests=[],
                fallback_triggered=True,
            )

        return StaticFilterResult(
            repo_path=str(self.repo_path),
            commit_hash=delta.commit_hash,
            total_discovered_tests=len(all_tests),
            selected_tests=selected,
            pruned_tests=pruned,
            fallback_triggered=False,
        )
