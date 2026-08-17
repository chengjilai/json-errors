"""json_errors — a JSON parser with precise error positions and recovery."""

# SPDX-License-Identifier: Apache-2.0

from .parser import JSONError, dump_tokens, loads, parse, render_errors

__all__ = ["JSONError", "dump_tokens", "loads", "parse", "render_errors"]
__version__ = "0.1.0"
