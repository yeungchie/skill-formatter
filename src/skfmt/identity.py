"""Single source of truth for the project's public names.

Keep the distribution name, console command and configuration file name here.
A future rename then touches this module and the packaging/editor manifests
instead of the whole code base.
"""

TOOL_NAME = "skfmt"
DIST_NAME = TOOL_NAME
CONFIG_NAME = f"{TOOL_NAME}.toml"
