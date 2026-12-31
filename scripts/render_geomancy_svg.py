#!/usr/bin/env python3
"""Thin CLI/import compatibility wrapper -> mcp_server.engines.render_geomancy_svg."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.render_geomancy_svg import *  # noqa: F401,F403
from mcp_server.engines.render_geomancy_svg import main

if __name__ == "__main__":
    main()
