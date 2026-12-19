import json
import os

def _truncate_torn_tail(path):
    """If the file doesn't end with a newline, cut it back to the last complete line."""
    if not os.path.exists(path):
        return
    with open(path, "rb+") as f:
        data = f.read()
        if data and not data.endswith(b"\n"):
            f.truncate(data.rfind(b"\n") + 1)   # rfind gives -1 if no newline: cut to 0

class WAL:
    """Write-ahead log: append-only file, one JSON record per line."""

    def __init__(self, path, fsync=True):
        _truncate_torn_tail(path)
        self.path = path
        self.fsync = fsync
        self.file = open(path, "a", encoding="utf-8", newline="\n")   # "a" = append, never overwrite

    def append(self, record):
        self.file.write(json.dumps(record) + "\n")
        self.file.flush()                       # Python buffer -> OS
        if self.fsync:
            os.fsync(self.file.fileno())        # OS -> disk

    def close(self):
        self.file.close()

    @staticmethod
    def read_all(path):
        """Return every complete record in the file, in order."""
        if not os.path.exists(path):
            return []
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().split("\n")

        records = []
        for i, line in enumerate(lines):
            if line == "":
                continue                         # the empty piece after the final "\n"
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                only_blank_after = all(rest == "" for rest in lines[i + 1:])
                if only_blank_after:
                    break                        # torn last write: ignore it
                raise ValueError(f"corrupt log record on line {i + 1}")
        return records