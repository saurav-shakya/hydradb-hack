"""Settings shared by the benchmark and the API. Read from env / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    hydradb_uri: str = field(default_factory=lambda: os.getenv("HYDRADB_URI", "bolt://127.0.0.1:7687"))
    hydradb_token: str = field(default_factory=lambda: os.getenv("HYDRADB_TOKEN", "local-development-token-32-bytes"))
    namespace: str = field(default_factory=lambda: os.getenv("WIREPATH_NAMESPACE", "multihop"))
    llm_model: str = field(default_factory=lambda: os.getenv("WIREPATH_LLM_MODEL", "claude-haiku-4-5"))
    data_dir: Path = ROOT / "bench" / "data"
    cache_dir: Path = ROOT / "bench" / "cache"
    results_dir: Path = ROOT / "results"

    def hydradb_store(self):
        from selfgraph import HydraDBStore

        return HydraDBStore(self.hydradb_uri, auth=("neo4j", self.hydradb_token))


settings = Settings()
