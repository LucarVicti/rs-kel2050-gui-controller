"""Entrypoint for RS PRO RS-KEL2050 GUI Controller."""

from rs_kel2050.ui.app import RSKEL2050App, main

__all__ = ["RSKEL2050App", "main"]

if __name__ == "__main__":
    main()
