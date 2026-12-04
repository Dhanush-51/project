"""One entry point for everything:   python -m memorymesh <command>

serve [--port N]    API + web UI              demo        narrated CLI walk-through
bench               hand-written scenarios    simulate    held-out ground-truth simulation
generated [N]       randomised scenarios      perf        throughput / latency
tune [N] [--save]   parameter search
"""

from __future__ import annotations

import runpy
import sys

COMMANDS = {
    "demo": "memorymesh.demo.cli",
    "bench": "memorymesh.eval.benchmark",
    "simulate": "memorymesh.eval.simulate",
    "generated": "memorymesh.eval.generated",
    "perf": "memorymesh.eval.perf",
    "calibration": "memorymesh.eval.calibration",
    "tune": "memorymesh.eval.tune",
}


def serve(argv):
    import uvicorn

    from memorymesh.api.config import Settings

    s = Settings()
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else s.port
    print(f"MemoryMesh running at http://{s.host}:{port}   (API docs at /docs)")
    uvicorn.run("memorymesh.api.main:app", host=s.host, port=port, log_level="warning")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else "help"
    if cmd == "serve":
        return serve(argv[1:])
    if cmd in COMMANDS:
        sys.argv = [COMMANDS[cmd]] + argv[1:]
        runpy.run_module(COMMANDS[cmd], run_name="__main__")
        return None
    print(__doc__)
    return None
