#!/usr/bin/env python3
"""Executa o Octano diretamente do código-fonte, sem instalar o pacote."""
import sys

from gitgh.app import main

if __name__ == "__main__":
    sys.exit(main())
