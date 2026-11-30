"""``sys.path`` bootstrap for ``After_IK_chest_wrap_geometry_fitting`` scripts.

Ensures ``Codes/``, ``Codes/b_Build_Model/``, ``Codes/c_Run_Tools/``,
``After_IK_chest_wrap_geometry_fitting/``, and ``.../diag/`` are importable
whether scripts are executed directly or imported from ``RUN_opensim_pipeline.py``.
"""

from __future__ import annotations

import os
import sys

FITTING_DIR = os.path.dirname(os.path.abspath(__file__))
DIAG_DIR = os.path.join(FITTING_DIR, "diag")
BUILD_MODEL_DIR = os.path.dirname(FITTING_DIR)
CODES_DIR = os.path.dirname(BUILD_MODEL_DIR)
RUN_TOOLS_DIR = os.path.join(CODES_DIR, "c_Run_Tools")

for _p in (CODES_DIR, BUILD_MODEL_DIR, RUN_TOOLS_DIR, FITTING_DIR, DIAG_DIR):
    if _p not in sys.path:
        sys.path.append(_p)
