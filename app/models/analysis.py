from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Repository(Base):
    __tablename__ = "repositories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repo_path: Mapped[str] = mapped_column(
        String(512), unique=True, index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    analyses: Mapped[list["CommitAnalysis"]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )


class CommitAnalysis(Base):
    __tablename__ = "commit_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False
    )
    commit_hash: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    short_hash: Mapped[str] = mapped_column(String(12), nullable=False)
    author_name: Mapped[str] = mapped_column(String(128), nullable=False)
    commit_message: Mapped[str] = mapped_column(Text, nullable=False)

    changed_files_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_discovered_tests: Mapped[int] = mapped_column(Integer, nullable=False)
    selected_tests_count: Mapped[int] = mapped_column(Integer, nullable=False)
    pruned_tests_count: Mapped[int] = mapped_column(Integer, nullable=False)
    reduction_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    fallback_triggered: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    repository: Mapped["Repository"] = relationship(back_populates="analyses")
    test_selections: Mapped[list["TestSelection"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )


class TestSelection(Base):
    __tablename__ = "test_selections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("commit_analyses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    test_path: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # "SELECTED" or "PRUNED"
    min_directory_distance: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    matched_source_file: Mapped[str | None] = mapped_column(String(512), nullable=True)
    stem_match: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    directly_modified: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    selection_reason: Mapped[str] = mapped_column(String(256), nullable=False)

    analysis: Mapped["CommitAnalysis"] = relationship(back_populates="test_selections")
