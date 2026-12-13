"""Ponto de entrada para ``python -m gitgh``."""
import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
