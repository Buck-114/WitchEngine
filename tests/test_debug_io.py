"""All-mode pure I/O console adapter tests."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from debug.io_session import FACTORIES, PureIODebugSession


def main():
    for mode in FACTORIES:
        session = PureIODebugSession(mode)
        snapshot = json.loads(session.snapshot_json())
        assert isinstance(snapshot, dict), (mode, snapshot)
        command = (
            {"kind": "tick", "payload": {"dt": 0.01, "held": []}}
            if mode == "fool_journey"
            else {"kind": "ai_pick"} if mode == "witch"
            else {"kind": "pick", "payload": {"position": 1}}
        )
        result = session.dispatch_json(json.dumps(command))
        assert "events" in result and "snapshot" in result, (mode, result)
        assert len(session.history) == 1
        print(f"OK   {mode}")

    try:
        PureIODebugSession.create_from_json("classic", "[]")
    except ValueError:
        pass
    else:
        raise AssertionError("non-object constructor options accepted")

    try:
        PureIODebugSession("classic").dispatch_json("not-json")
    except json.JSONDecodeError:
        pass
    else:
        raise AssertionError("invalid command JSON accepted")
    print("all pure I/O modes passed")


if __name__ == "__main__":
    main()
