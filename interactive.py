"""Launch the Eru interactive shell."""

import sys

from eru.runtime.interactive import main


if __name__ == "__main__":
    main(sys.argv[1:])
