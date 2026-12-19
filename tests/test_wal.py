import pytest
from pykv.wal import WAL


def test_append_and_read_back(tmp_path):
    path = str(tmp_path / "wal.log")
    wal = WAL(path)
    wal.append({"op": "SET", "key": "a", "value": "1"})
    wal.append({"op": "DEL", "key": "a"})
    wal.close()
    assert WAL.read_all(path) == [
        {"op": "SET", "key": "a", "value": "1"},
        {"op": "DEL", "key": "a"},
    ]


def test_missing_file_gives_empty_list(tmp_path):
    assert WAL.read_all(str(tmp_path / "nothing.log")) == []


def test_torn_last_line_is_ignored(tmp_path):
    path = tmp_path / "wal.log"
    path.write_text('{"op": "SET", "key": "a", "value": "1"}\n{"op": "SET", "ke')
    assert WAL.read_all(str(path)) == [{"op": "SET", "key": "a", "value": "1"}]


def test_corrupt_middle_line_raises(tmp_path):
    path = tmp_path / "wal.log"
    path.write_text('{"op": "DEL", "key": "a"}\ngarbage\n{"op": "DEL", "key": "b"}\n')
    with pytest.raises(ValueError):
        WAL.read_all(str(path))


def test_reopening_appends_instead_of_overwriting(tmp_path):
    path = str(tmp_path / "wal.log")
    first = WAL(path)
    first.append({"op": "DEL", "key": "a"})
    first.close()
    second = WAL(path)
    second.append({"op": "DEL", "key": "b"})
    second.close()
    assert len(WAL.read_all(path)) == 2


def test_values_with_spaces_and_unicode(tmp_path):
    path = str(tmp_path / "wal.log")
    wal = WAL(path)
    wal.append({"op": "SET", "key": "k", "value": "hello  big world नमस्ते"})
    wal.close()
    assert WAL.read_all(path)[0]["value"] == "hello  big world नमस्ते"

def test_appending_after_torn_tail_keeps_log_readable(tmp_path):
    path = tmp_path / "wal.log"
    path.write_text('{"op": "DEL", "key": "a"}\n{"op": "SET", "ke')
    wal = WAL(str(path))
    wal.append({"op": "DEL", "key": "b"})
    wal.close()
    assert WAL.read_all(str(path)) == [
        {"op": "DEL", "key": "a"},
        {"op": "DEL", "key": "b"},
    ]