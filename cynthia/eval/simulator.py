"""A managed simulator subprocess; no opponent source imports."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Simulator:
    def __enter__(self):
        self.proc = subprocess.Popen(["node", str(ROOT / "scripts/simulator.cjs")],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        return self

    def call(self, **message):
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("Simulator exited unexpectedly")
        result = json.loads(line)
        if isinstance(result, dict) and "error" in result:
            raise RuntimeError(result["error"])
        return result

    def __exit__(self, *args):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()
