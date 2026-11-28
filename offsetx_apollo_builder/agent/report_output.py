"""Private, atomic publication of derived report files."""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile


@contextmanager
def private_output(path: Path):
    """Publish a complete private file; never use a predictable staging name."""
    with tempfile.TemporaryDirectory(prefix=".report-", dir=path.parent) as directory:
        staged = Path(directory) / path.name
        yield staged
        if not staged.is_file() or staged.is_symlink():
            raise OSError("Report renderer did not produce a regular file")
        os.chmod(staged, 0o600)
        os.replace(staged, path)
