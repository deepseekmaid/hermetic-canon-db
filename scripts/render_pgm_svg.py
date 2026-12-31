#!/usr/bin/env python3
"""CLI wrapper delegating to mcp_server.engines.render_pgm_svg (single-package Wheel architecture)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.render_pgm_svg import (  # noqa: F401, E402
    DIAGRAM_ENTITY_MAP,
    STANDARD_12_DIAGRAMS,
    compile_pgm_stroke_program,
    main,
    render_pgm_diagram,
    run_self_test,
)

if __name__ == "__main__":
    main()
