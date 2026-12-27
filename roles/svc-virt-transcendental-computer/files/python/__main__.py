import sys

try:
    from transcendental_computer.cli import main
except (ImportError, SyntaxError) as error:
    sys.exit(
        f"FAIL: Python 3.11 or newer is needed, as in Debian 12, Ubuntu 24.04 and Arch; update the system first ({error})"
    )

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
