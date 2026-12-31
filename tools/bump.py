"""Print the version, after raising it if asked: bump.py {current,patch,minor,major}"""

import re
import sys
from pathlib import Path

FILE = Path(__file__).parents[1] / "claude_monitor/__init__.py"
PARTS = ("major", "minor", "patch")


def bump(version, part):
    numbers = [int(n) for n in version.split(".")]
    if part != "current":
        i = PARTS.index(part)
        numbers[i:] = [numbers[i] + 1] + [0] * (2 - i)
    return ".".join(map(str, numbers))


if __name__ == "__main__":
    source = FILE.read_text()
    old = re.search(r'__version__ = "(\d+\.\d+\.\d+)"', source)[1]
    new = bump(old, sys.argv[1])
    FILE.write_text(source.replace(f'"{old}"', f'"{new}"'))
    print(new)
