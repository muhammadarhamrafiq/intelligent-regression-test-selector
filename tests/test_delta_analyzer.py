from pathlib import Path

import pytest
from git import Repo

from app.schemas.delta import ChangeType
from app.services.delta_analyzer import (
    CodeDeltaAnalyzer,
    CommitNotFoundError,
    InvalidRepositoryError,
)


@pytest.fixture
def sample_repo(tmp_path: Path) -> Repo:
    """Create a disposable local Git repository with a deterministic commit history."""
    repo = Repo.init(tmp_path)
    with repo.config_writer() as config:
        config.set_value("user", "name", "Test Author")
        config.set_value("user", "email", "author@example.com")

    # Commit 1: Root commit (no parent)
    src_dir = tmp_path / "app"
    tests_dir = tmp_path / "tests"
    src_dir.mkdir()
    tests_dir.mkdir()

    calc_file = src_dir / "calculator.py"
    calc_file.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")

    test_file = tests_dir / "test_calculator.py"
    test_file.write_text(
        "from app.calculator import add\n\ndef test_add():\n"
        "    assert add(1, 2) == 3\n",
        encoding="utf-8",
    )

    repo.index.add(["app/calculator.py", "tests/test_calculator.py"])
    repo.index.commit("feat: initial calculator module")

    # Commit 2: Modify source file and add a new helper file
    calc_file.write_text(
        "def add(a, b):\n    return a + b\n\ndef sub(a, b):\n    return a - b\n",
        encoding="utf-8",
    )
    utils_file = src_dir / "utils.py"
    utils_file.write_text("VERSION = '1.0'\n", encoding="utf-8")

    repo.index.add(["app/calculator.py", "app/utils.py"])
    repo.index.commit("feat: add subtraction and utils")

    # Commit 3: Rename utils.py -> helpers.py and delete test_calculator.py
    repo.index.move(["app/utils.py", "app/helpers.py"])
    repo.index.remove(["tests/test_calculator.py"], working_tree=True)
    repo.index.commit("refactor: rename utils and remove old test")

    return repo


def test_analyze_root_commit(sample_repo: Repo) -> None:
    root_sha = list(sample_repo.iter_commits())[-1].hexsha
    analyzer = CodeDeltaAnalyzer(sample_repo.working_dir)

    delta = analyzer.analyze_commit(root_sha)

    assert delta.commit_hash == root_sha
    assert delta.author_name == "Test Author"
    assert delta.message == "feat: initial calculator module"
    assert len(delta.changed_files) == 2

    files_by_path = {f.file_path: f for f in delta.changed_files}
    assert files_by_path["app/calculator.py"].change_type == ChangeType.ADDED
    assert files_by_path["app/calculator.py"].is_test_file is False
    assert files_by_path["app/calculator.py"].insertions == 2

    assert files_by_path["tests/test_calculator.py"].change_type == ChangeType.ADDED
    assert files_by_path["tests/test_calculator.py"].is_test_file is True
    assert len(delta.changed_source_files) == 1
    assert len(delta.changed_test_files) == 1


def test_analyze_modified_and_added_files(sample_repo: Repo) -> None:
    second_sha = list(sample_repo.iter_commits())[1].hexsha
    analyzer = CodeDeltaAnalyzer(sample_repo.working_dir)

    delta = analyzer.analyze_commit(second_sha)
    files_by_path = {f.file_path: f for f in delta.changed_files}

    assert files_by_path["app/calculator.py"].change_type == ChangeType.MODIFIED
    assert files_by_path["app/calculator.py"].insertions == 3
    assert files_by_path["app/utils.py"].change_type == ChangeType.ADDED
    assert files_by_path["app/utils.py"].insertions == 1


def test_analyze_renamed_and_deleted_files(sample_repo: Repo) -> None:
    analyzer = CodeDeltaAnalyzer(sample_repo.working_dir)
    delta = analyzer.analyze_commit("HEAD")

    files_by_path = {f.file_path: f for f in delta.changed_files}

    renamed = files_by_path["app/helpers.py"]
    assert renamed.change_type == ChangeType.RENAMED
    assert renamed.previous_path == "app/utils.py"

    deleted = files_by_path["tests/test_calculator.py"]
    assert deleted.change_type == ChangeType.DELETED
    assert deleted.is_test_file is True


def test_invalid_repository_raises_error(tmp_path: Path) -> None:
    with pytest.raises(InvalidRepositoryError):
        CodeDeltaAnalyzer(tmp_path)


def test_unknown_commit_raises_error(sample_repo: Repo) -> None:
    analyzer = CodeDeltaAnalyzer(sample_repo.working_dir)
    with pytest.raises(CommitNotFoundError):
        analyzer.analyze_commit("deadbeef1234567890")
