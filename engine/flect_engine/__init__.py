"""Flect for Linux - engine layer.

File operations core. Every operation follows the safety rules:
- the original file is never modified
- output is created next to the original, with a " (2)" suffix on collision
"""

__version__ = "0.1.0"
