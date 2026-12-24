"""Optional argv wrapper for locally managed native execution resources."""

import os
import shlex

from . import site_settings
from .errors import ValidationError


ENVIRONMENT_VARIABLE = "VCO_ISF_COMMAND_TEMPLATE"


def _template(purpose: str) -> tuple[str, str]:
    """Return the template and its origin. The environment replaces the site settings, also when empty."""
    if ENVIRONMENT_VARIABLE in os.environ:
        return os.environ[ENVIRONMENT_VARIABLE], ENVIRONMENT_VARIABLE
    templates = site_settings.load().get("command_templates", {})
    name = purpose if purpose in templates else "default"
    return templates.get(name, ""), f"command_templates.{name}"


def wrap_command(command: list[str], *resources: str, purpose: str = "default") -> list[str]:
    """Wrap a child command once per resource, in the order given."""
    template, origin = _template(purpose)
    if not template.strip():
        return command

    try:
        tokens = shlex.split(template)
    except ValueError as exc:
        raise ValidationError(f"Invalid {origin}: {exc}") from exc
    if (
        tokens.count("{command}") != 1
        or "{resource}" not in tokens
        or tokens[0] in ("", "{resource}", "{command}")
    ):
        raise ValidationError(
            f"{origin} requires a wrapper executable, {{resource}} and exactly one {{command}} as separate arguments"
        )

    index = tokens.index("{command}")
    argv = command
    for resource in reversed(resources):
        wrapper = [resource if token == "{resource}" else token for token in tokens]
        argv = wrapper[:index] + argv + wrapper[index + 1:]
    return argv
