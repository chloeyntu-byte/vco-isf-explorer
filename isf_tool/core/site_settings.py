"""Personal settings of one installation, read from an optional overlay folder.

The folder is ``$VCO_ISF_PRIVATE_ROOT`` (an empty value turns it off), else
``private/`` in a source checkout. Its ``config/site.json`` is described in
docs/OVERLAY.md. Without the file every setting is neutral.
"""

import json
import os
from pathlib import Path

from ..resources import SOURCE_ROOT
from .errors import ValidationError


ROOT_VARIABLE = "VCO_ISF_PRIVATE_ROOT"
SCHEMA = "vco.isf-site.v1"
KEYS = {"schema", "command_templates"}
TEMPLATE_PURPOSES = {"default", "optimizer"}


def private_root():
    """Return the overlay folder, or None when this installation has none."""
    value = os.environ.get(ROOT_VARIABLE)
    if value is not None:
        if not value.strip():
            return None
        root = Path(value).expanduser().resolve()
        if not root.is_dir():
            raise ValidationError(f"{ROOT_VARIABLE} is not a folder: {root}")
        return root
    root = SOURCE_ROOT / "private"
    # run.py marks a source checkout; an installed package has no overlay folder.
    return root if root.is_dir() and (SOURCE_ROOT / "run.py").is_file() else None


def load():
    """Read the settings file. A damaged file is an error, never an empty one."""
    root = private_root()
    path = root / "config" / "site.json" if root else None
    if path is None or not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError(f"Cannot read site settings {path}: {exc}") from exc
    if not isinstance(value, dict) or value.get("schema") != SCHEMA:
        raise ValidationError(f"Site settings need schema {SCHEMA}: {path}")
    templates = value.get("command_templates", {})
    unknown = sorted(k for k in set(value) - KEYS if not k.startswith("_"))
    if (unknown or not isinstance(templates, dict) or set(templates) - TEMPLATE_PURPOSES
            or not all(isinstance(item, str) for item in templates.values())):
        raise ValidationError(f"Unsupported site settings in {path}" + (": " + ", ".join(unknown) if unknown else ""))
    return value
