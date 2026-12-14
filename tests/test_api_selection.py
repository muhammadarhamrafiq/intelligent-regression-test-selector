from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from git import Repo
from httpx import ASGITransport, AsyncClient

from app.core.database import engine, init_db
from app.main import app

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
async def _reset_db_engine() -> AsyncGenerator[None]:
    await init_db()
    yield
    await engine.dispose()


@pytest.fixture
def sample_git_repo(tmp_path: Path) -> Path:
    """Create a temporary multi-module Git repository with a feature commit."""
    repo = Repo.init(tmp_path)
    with repo.config_writer() as config:
        config.set_value("user", "name", "Eval Demo")
        config.set_value("user", "email", "demo@example.com")

    files = {
        "app/payments/stripe.py": "def charge():\n    return True\n",
        "app/users/profile.py": "def get_user():\n    return {}\n",
        "app/orders/cart.py": "def checkout():\n    return True\n",
        "tests/payments/test_stripe.py": "def test_charge():\n    assert True\n",
        "tests/users/test_profile.py": "def test_user():\n    assert True\n",
        "tests/orders/test_cart.py": "def test_checkout():\n    assert True\n",
    }
    for rel_path, content in files.items():
        full_path = tmp_path / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")

    repo.index.add(list(files.keys()))
    repo.index.commit("chore: initial multi-module codebase")

    # Modify only payments module in the target commit
    (tmp_path / "app/payments/stripe.py").write_text(
        "def charge(amount: int = 100):\n    return amount > 0\n",
        encoding="utf-8",
    )
    repo.index.add(["app/payments/stripe.py"])
    repo.index.commit("feat(payments): validate positive charge amount")

    return tmp_path


@pytest.mark.asyncio
async def test_select_tests_end_to_end_and_persistence(sample_git_repo: Path) -> None:
    await init_db()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/select-tests",
            json={
                "repo_path": str(sample_git_repo),
                "commit_sha": "HEAD",
                "max_directory_distance": 0,
            },
        )
        assert response.status_code == 201
        data = response.json()

        assert data["total_discovered_tests"] == 3
        assert data["selected_tests_count"] == 1
        assert data["pruned_tests_count"] == 2
        assert data["reduction_percentage"] == 66.67
        assert data["fallback_triggered"] is False
        assert (
            data["recommended_pytest_command"] == "pytest tests/payments/test_stripe.py"
        )
        assert [t["test_path"] for t in data["selected_tests"]] == [
            "tests/payments/test_stripe.py"
        ]

        # Verify PostgreSQL persistence via GET /api/v1/analyses
        history_resp = await client.get("/api/v1/analyses")
        assert history_resp.status_code == 200
        analyses = history_resp.json()
        assert any(item["analysis_id"] == data["analysis_id"] for item in analyses)


@pytest.mark.asyncio
async def test_select_tests_invalid_repo_returns_400(tmp_path: Path) -> None:
    await init_db()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/select-tests",
            json={"repo_path": str(tmp_path / "nonexistent"), "commit_sha": "HEAD"},
        )
        assert response.status_code == 400


@pytest.mark.asyncio
async def test_select_tests_missing_commit_returns_404(sample_git_repo: Path) -> None:
    await init_db()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/select-tests",
            json={"repo_path": str(sample_git_repo), "commit_sha": "deadbeef1234"},
        )
        assert response.status_code == 404
