import pytest

from app.core.errors import AppError
from app.services.storage import LocalDiskStorage


def test_local_storage_confines_paths_to_base(tmp_path) -> None:
    storage = LocalDiskStorage(str(tmp_path / "docs"))
    saved = storage.save("JOB-1/file.txt", b"safe")
    assert storage.read(saved) == b"safe"
    with pytest.raises(AppError):
        storage.save("../outside.txt", b"no")
    with pytest.raises(AppError):
        storage.read(str(tmp_path / "outside.txt"))
