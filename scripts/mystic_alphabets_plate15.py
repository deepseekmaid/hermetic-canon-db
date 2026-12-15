"""Thin compatibility wrapper for mcp_server.engines.mystic_alphabets_plate15."""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from mcp_server.engines import mystic_alphabets_plate15 as _impl

globals().update({k: v for k, v in vars(_impl).items() if not k.startswith("__")})
