"""Golden baseline (Control 2026-12-05, code audit step 0): the offline demo build (made-up
programme, fake models, the real config) frozen as files. tests/test_golden.py asserts every
build gives byte-identical output after normalising what changes per run (build time, the temp
root). It is the "behaviour unchanged" proof for refactors in every session.

A deliberate behaviour change updates the baseline, reviewed as a diff:
    python -m tests.golden.snapshot
"""
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = {"page.json": "page.json", "report.json": "report.json", "rationale.json": "rationale.json",
         "rationale.md": "rationale.md", "Default.html": "page.html"}
VOLATILE = [(re.compile(r'"(built_at|at)": "\d{4}-\d{2}-\d{2}T[0-9:.]+(?:Z|[+-]\d{2}:\d{2})"'),
             r'"\1": "<TIME>"')]


def normalise(text: str, root: Path) -> str:
    text = text.replace(str(root), "<ROOT>")
    for rx, sub in VOLATILE:
        text = rx.sub(sub, text)
    return text


def build() -> dict[str, str]:
    """{golden file name: normalised text} from a fresh offline demo build."""
    from tests.fixtures import demo_root as demo
    root = demo.build_demo_root(Path(tempfile.mkdtemp()) / "root")
    d = root / "data" / "pages" / demo.SLUG
    return {gold: normalise((d / src).read_text(encoding="utf-8"), root) for src, gold in FILES.items()}


def main() -> int:
    for name, text in build().items():
        (HERE / name).write_text(text, encoding="utf-8")
        print(f"wrote tests/golden/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
