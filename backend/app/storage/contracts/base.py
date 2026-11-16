"""One storage contract for independent SQL and S3 implementations.

This stage exposes only infrastructure operations. Domain repositories are added
in subsequent stages without coupling application services to boto3/SQLAlchemy.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class ProbeObject:
    metadata: dict[str, Any]
    data: bytes


@dataclass(frozen=True)
class StorageStatus:
    mode: str
    provider: str
    state: str
    schema_version: int
    records_count: int
    blobs_count: int
    details: dict[str, str]


class StorageBackend(ABC):
    @abstractmethod
    def initialize(self) -> None: ...

    @abstractmethod
    def check_ready(self) -> None: ...

    @abstractmethod
    def status(self) -> StorageStatus: ...

    @abstractmethod
    def write_probe(self, probe_id: str, metadata: dict[str, Any], data: bytes) -> None: ...

    @abstractmethod
    def read_probe(self, probe_id: str) -> ProbeObject: ...

    @abstractmethod
    def delete_probe(self, probe_id: str) -> None: ...

    @abstractmethod
    def close(self) -> None: ...
