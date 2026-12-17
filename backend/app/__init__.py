"""CareProof AI backend package."""
import os, sys
# ReportLab was installed to a user-local directory in this sandbox (no system write access).
_p = os.path.expanduser("~/.local/pydeps")
if os.path.isdir(_p) and _p not in sys.path:
    sys.path.insert(0, _p)
