# -*- coding: utf-8 -*-
"""Bootstrap helpers so the app runs from any folder name/location.

The code historically imported ``prot.*`` which only works when this folder is
literally named ``prot`` and its parent is on ``sys.path``.  On a new machine
people often rename the folder (or copy only its contents), which made every
``from prot.config ...`` fail.  ``ensure_package`` registers this folder as the
``prot`` package when needed, so both ``from prot.x`` and ``from x`` work.
"""

import importlib.util
import os
import sys
import types


def project_dir():
    return os.path.dirname(os.path.abspath(__file__))


def ensure_package():
    """Make the current folder importable as the ``prot`` package."""
    base = project_dir()
    if base not in sys.path:
        sys.path.insert(0, base)

    existing = sys.modules.get("prot")
    if existing is not None:
        paths = getattr(existing, "__path__", None) or []
        for p in paths:
            try:
                if os.path.abspath(p) == base:
                    return existing
            except Exception:
                continue

    # A real package at this location already works (folder called "prot").
    try:
        spec = importlib.util.find_spec("prot")
        origin = getattr(spec, "origin", None) if spec else None
        if origin and os.path.dirname(os.path.abspath(origin)) == base:
            return importlib.import_module("prot")
    except Exception:
        pass

    pkg = types.ModuleType("prot")
    pkg.__path__ = [base]
    pkg.__file__ = os.path.join(base, "__init__.py")
    pkg.__package__ = "prot"
    sys.modules["prot"] = pkg
    return pkg
