"""
idotmatrix.

Async library to control iDotMatrix pixel displays (16x16, 32x32, 64x64 and 24x48) over Bluetooth Low Energy, without
the official iDotMatrix app.
"""

__author__ = "Kalle Minkner, Jon-Mailes Graeffe"
__credits__ = (
    "everyone who thankfully helped with the reverse-engineering. You are awesome!"
)

from .client import IDotMatrixClient
from .screensize import ScreenSize

__all__ = ["IDotMatrixClient", "ScreenSize"]
