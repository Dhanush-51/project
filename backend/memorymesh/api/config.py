"""Runtime configuration (environment-driven, no extra dependency)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent


def _env_path(name: str, default: Path) -> Path:
    return Path(os.environ.get(name, default)).expanduser().resolve()


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: _env_path("MEMORYMESH_DATA", BACKEND_ROOT / "data"))
    static_dir: Path = field(default_factory=lambda: _env_path("MEMORYMESH_STATIC", REPO_ROOT / "frontend" / "dist"))
    host: str = field(default_factory=lambda: os.environ.get("MEMORYMESH_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("MEMORYMESH_PORT", "8765")))
    save_debounce_s: float = 0.7
    cors_origins: tuple = ("http://localhost:5173", "http://127.0.0.1:5173")

    @property
    def state_file(self) -> Path:
        return self.data_dir / "mesh.json"
