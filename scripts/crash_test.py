"""Crash-recovery test: write data, kill the server abruptly, restart, verify."""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pykv.client import Client

ROUNDS = 3
KEYS_PER_ROUND = 200


def check(condition, message):
    if not condition:
        print("FAILED:", message)
        sys.exit(1)


def start_server(wal_path):
    """Start the server as a separate process. Returns (process, port, banner)."""
    proc = subprocess.Popen(
        [sys.executable, "-m", "pykv.server", "--port", "0", "--wal", wal_path],
        stdout=subprocess.PIPE, text=True, cwd=ROOT,
    )
    banner = proc.stdout.readline().strip()
    match = re.search(r":(\d+) ", banner)
    if not match:
        proc.kill()
        raise RuntimeError(f"server did not start properly: {banner!r}")
    return proc, int(match.group(1)), banner


def crash(proc):
    """Kill the process instantly. No shutdown code, no close(), no flush."""
    proc.kill()
    proc.wait()
    proc.stdout.close()
    print("   KILLED the server abruptly")


def main():
    expected = {}      # key -> value that MUST survive
    deleted = []       # keys that must stay deleted
    ttl_keys = []      # keys that must still have a TTL

    with tempfile.TemporaryDirectory() as folder:
        wal = os.path.join(folder, "crash.log")

        for round_no in range(1, ROUNDS + 2):          # rounds 1-3 write, round 4 only verifies
            proc, port, banner = start_server(wal)
            print(f"[start {round_no}] {banner}")

            with Client(port=port) as c:
                # ---- verify everything written before the last crash ----
                for key, value in expected.items():
                    reply = c.command(f"GET {key}")
                    check(reply == f"VALUE {value}",
                          f"{key}: expected {value!r}, got {reply!r}")
                for key in deleted:
                    check(c.command(f"GET {key}") == "NOT_FOUND",
                          f"{key} should still be deleted")
                for key in ttl_keys:
                    reply = c.command(f"TTL {key}")
                    check(reply.startswith("TTL ") and int(reply.split()[1]) > 0,
                          f"{key} lost its TTL (got {reply!r})")
                print(f"   verified {len(expected)} keys, {len(deleted)} deletions, "
                      f"{len(ttl_keys)} TTLs")

                # ---- write new data (rounds 1-3 only) ----
                if round_no <= ROUNDS:
                    for i in range(KEYS_PER_ROUND):
                        key = f"r{round_no}-key{i}"
                        value = f"value {i} from round {round_no}"
                        check(c.command(f"SET {key} {value}") == "OK", f"SET {key} failed")
                        expected[key] = value

                    key = f"r{round_no}-key1"                      # overwrite one key
                    check(c.command(f"SET {key} overwritten") == "OK", "overwrite failed")
                    expected[key] = "overwritten"

                    key = f"r{round_no}-key0"                      # delete one key
                    check(c.command(f"DEL {key}") == "OK", "DEL failed")
                    del expected[key]
                    deleted.append(key)

                    key = f"session-{round_no}"                    # key with a TTL
                    check(c.command(f"SET {key} active") == "OK", "SET session failed")
                    check(c.command(f"EXPIRE {key} 3600") == "OK", "EXPIRE failed")
                    expected[key] = "active"
                    ttl_keys.append(key)

                    print(f"   wrote {KEYS_PER_ROUND} keys + 1 overwrite + 1 delete + 1 TTL key")

                crash(proc)                                         # abrupt kill

            if round_no == 2:                                       # simulate a torn write
                with open(wal, "a", encoding="utf-8") as f:
                    f.write('{"op": "SET", "ke')
                print("   added a half-written line to the log (simulated crash mid-write)")

    print(f"\nPASSED: all {len(expected)} keys, {len(deleted)} deletions and "
          f"{len(ttl_keys)} TTLs survived {ROUNDS} abrupt kills")


if __name__ == "__main__":
    main()