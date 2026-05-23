"""Configuration loading and defaults."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Set

DEFAULT_DATA_DIR = Path(os.environ.get("DIFFSENSE_HOME", Path.home() / ".diffsense"))

# File extensions diffsense will actually send to the LLM. Binary and
# vendored paths get a stub heuristic comment instead.
DEFAULT_REVIEW_EXTENSIONS: Set[str] = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".rb", ".java",
    ".kt", ".swift", ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".php",
    ".scala", ".sh", ".bash", ".sql", ".yaml", ".yml", ".toml", ".tf",
    ".dockerfile", ".md", ".html", ".css", ".scss",
}

DEFAULT_IGNORE_PATHS: Set[str] = {
    "package-lock.json", "yarn.lock", "poetry.lock", "Pipfile.lock",
    "Cargo.lock", "go.sum", "pnpm-lock.yaml",
}


@dataclass
class Config:
    data_dir: Path = field(default_factory=lambda: DEFAULT_DATA_DIR)

    # Review scope
    max_hunks_per_file: int = 20
    max_chars_per_hunk: int = 4000
    max_files_per_review: int = 50

    review_extensions: Set[str] = field(default_factory=lambda: set(DEFAULT_REVIEW_EXTENSIONS))
    ignore_paths: Set[str] = field(default_factory=lambda: set(DEFAULT_IGNORE_PATHS))

    # LLM
    llm_provider: str = "anthropic"           # anthropic | openai | mimo
    llm_model: str = "claude-sonnet-4-5"
    temperature: float = 0.1

    openai_api_key: Optional[str] = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY"))
    anthropic_api_key: Optional[str] = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY"))
    mimo_api_key: Optional[str] = field(default_factory=lambda: os.environ.get("MIMO_API_KEY"))
    mimo_base_url: str = "https://100t.xiaomimimo.com/v1"

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
