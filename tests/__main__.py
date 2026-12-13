"""python -m tests: all tests in several processes. See parallel.py."""
import sys

from .parallel import main

if __name__ == "__main__":
    sys.exit(main())
