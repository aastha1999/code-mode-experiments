"""Run one model-written program inside the container.

The program must assign its answer to `result`. This runner is infrastructure:
it does not contain the grouping or counting solution.
"""

import json
import os
import sys
import traceback

sys.path.insert(0, "/work")
from api import Api

api = Api(os.environ.get("ISSUES_PATH", "/data/issues.json"))
namespace = {"api": api, "result": None}

try:
    with open("/work/program.py", encoding="utf-8") as handle:
        source = handle.read()
    exec(source, namespace, namespace)  # noqa: S102 - container-only, not the host
    print(json.dumps({"ok": True, "result": namespace.get("result")}, default=str))
except Exception:
    print(json.dumps({"ok": False, "error": traceback.format_exc()}))
