import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_LINE_LENGTH = 100


def main() -> int:
    failures = []
    for directory in (ROOT / "src", ROOT / "tests"):
        for path in sorted(directory.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            try:
                ast.parse(source, filename=str(path))
            except SyntaxError as error:
                failures.append(f"{path.relative_to(ROOT)}: syntax error on line {error.lineno}")
                continue

            for number, line in enumerate(source.splitlines(), start=1):
                if line != line.rstrip():
                    failures.append(f"{path.relative_to(ROOT)}:{number}: trailing whitespace")
                if "\t" in line:
                    failures.append(f"{path.relative_to(ROOT)}:{number}: tab indentation")
                if len(line) > MAX_LINE_LENGTH:
                    failures.append(
                        f"{path.relative_to(ROOT)}:{number}: "
                        f"line exceeds {MAX_LINE_LENGTH} characters"
                    )

    if failures:
        print("\n".join(failures))
        return 1
    print("Python source checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
