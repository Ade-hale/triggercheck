#!/usr/bin/env python3
"""Repo-root shim so `python3 triggercheck.py ...`, evaluate.py and
the test suite work without installing. Real code: src/triggercheck/."""
import importlib.util
import os
import sys

_core_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "src", "triggercheck", "core.py")
_spec = importlib.util.spec_from_file_location("triggercheck_core",
                                               _core_path)
_core = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_core)
globals().update({k: v for k, v in vars(_core).items()
                  if not k.startswith("__")})

if __name__ == "__main__":
    sys.exit(main())
