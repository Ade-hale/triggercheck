"""triggercheck (provisional name): set-level trigger-collision check
for installed agent skills. Hard tier is trustworthy; suspect tier is
a candidate list, not a verdict."""
from .core import (analyze, classify_pair, discover_roots, enrich,
                   load_ignore, load_rules, main, render, scan_dir,
                   scan_paths, set_rules)

__version__ = "0.1.0"
__all__ = ["analyze", "classify_pair", "discover_roots", "enrich",
           "load_ignore", "load_rules", "main", "render", "scan_dir",
           "scan_paths", "set_rules", "__version__"]
