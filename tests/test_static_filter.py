from pathlib import Path

import pytest
from git import Repo

from app.services.delta_analyzer import CodeDeltaAnalyzer
from app.services.static_filter import StaticBoundaryFilter


@pytest.fixture
def multi_module_repo(tmp_path: Path) -> Repo:
    """
    Create a multi-module Git repository with isolated billing,
    auth, and notification tests.
    """
    repo = Repo.init(tmp_path)
    with repo.config_writer() as config:
        config.set_value("user", "name", "Test Author")
        config.set_value("user", "email", "author@example.com")

    files = {
        "pyproject.toml": "[project]\nname = 'demo'\n",
        "app/billing/invoice.py": "def total(x):\n    return x\n",
        "app/billing/tax.py": "def vat(x):\n    return x * 0.2\n",
        "app/auth/login.py": "def authenticate():\n    return True\n",
        "app/notifications/email.py": "def send():\n    pass\n",
        "tests/billing/test_invoice.py": "def test_total():\n    assert True\n",
        "tests/billing/test_tax.py": "def test_vat():\n    assert True\n",
        "tests/auth/test_login.py": "def test_auth():\n    assert True\n",
        "tests/notifications/test_email.py": "def test_send():\n    assert True\n",
    }

    for rel_path, content in files.items():
        full_path = tmp_path / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")

    repo.index.add(list(files.keys()))
    repo.index.commit("chore: initial multi-module structure")
    return repo


def test_prunes_unrelated_modules_when_billing_changes(multi_module_repo: Repo) -> None:
    repo_root = Path(multi_module_repo.working_dir)
    invoice_file = repo_root / "app/billing/invoice.py"
    invoice_file.write_text("def total(x):\n    return x + 10\n", encoding="utf-8")
    multi_module_repo.index.add(["app/billing/invoice.py"])
    multi_module_repo.index.commit("fix(billing): adjust invoice total calculation")

    delta = CodeDeltaAnalyzer(repo_root).analyze_commit("HEAD")
    # Strict distance=0 keeps only tests inside the same logical module ('billing')
    static_filter = StaticBoundaryFilter(repo_root, max_directory_distance=0)
    result = static_filter.filter_tests(delta)

    selected_paths = {t.test_path for t in result.selected_tests}
    assert result.total_discovered_tests == 4
    assert selected_paths == {
        "tests/billing/test_invoice.py",
        "tests/billing/test_tax.py",
    }
    assert set(result.pruned_tests) == {
        "tests/auth/test_login.py",
        "tests/notifications/test_email.py",
    }
    assert result.reduction_percentage == 50.0
    assert result.fallback_triggered is False


def test_retains_directly_modified_test_file(multi_module_repo: Repo) -> None:
    repo_root = Path(multi_module_repo.working_dir)
    auth_test = repo_root / "tests/auth/test_login.py"
    auth_test.write_text("def test_auth():\n    assert 1 == 1\n", encoding="utf-8")
    multi_module_repo.index.add(["tests/auth/test_login.py"])
    multi_module_repo.index.commit("test(auth): strengthen login assertion")

    delta = CodeDeltaAnalyzer(repo_root).analyze_commit("HEAD")
    result = StaticBoundaryFilter(repo_root, max_directory_distance=0).filter_tests(
        delta
    )

    assert [t.test_path for t in result.selected_tests] == ["tests/auth/test_login.py"]
    assert result.selected_tests[0].directly_modified is True
    assert result.reduction_percentage == 75.0


def test_global_config_change_triggers_full_fallback(multi_module_repo: Repo) -> None:
    repo_root = Path(multi_module_repo.working_dir)
    pyproject = repo_root / "pyproject.toml"
    pyproject.write_text(
        "[project]\nname = 'demo'\nversion = '0.2.0'\n", encoding="utf-8"
    )
    multi_module_repo.index.add(["pyproject.toml"])
    multi_module_repo.index.commit("build: bump project version")

    delta = CodeDeltaAnalyzer(repo_root).analyze_commit("HEAD")
    result = StaticBoundaryFilter(repo_root, max_directory_distance=0).filter_tests(
        delta
    )

    assert result.fallback_triggered is True
    assert result.selected_count == 4
    assert result.pruned_count == 0
