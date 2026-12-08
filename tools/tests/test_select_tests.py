"""`tools/select_tests.py` gives the commands of the "When to run" table of AGENTS.md.

The drift check reads the table. Each row of the table must have a row of `ROWS` in the same order, with
the same code spans in the first column and the same commands in the second column. A sample file of each
row must give each command of that row. Edit the table and the tool together.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import select_tests as st

AGENTS = Path(__file__).resolve().parents[2] / "AGENTS.md"
PYPROJECT = '[tool.pytest.ini_options]\nmarkers = ["pace: x", "ring_slow: x", "camera_hardware: x"]\n'


def table() -> list[tuple[str, str]]:
    text = AGENTS.read_text(encoding="utf-8").split("### When to run", 1)[1].split("\n### ", 1)[0]
    lines = [line for line in text.splitlines() if line.startswith("|")][2:]  # no header, no separator
    return [tuple(cell.strip() for cell in line.strip().strip("|").split("|")) for line in lines]


def table_commands(cell: str) -> set[str]:
    spans = {s for s in re.findall(r"`([^`]+)`", cell) if s.startswith(("uv run pytest", "npm run", "npx "))}
    return spans | ({st.QUICK} if "quick set" in cell else set())


def sample(pattern: str) -> str:
    return pattern.replace("**", "x.py").replace("*", "x") + ("x.md" if pattern.endswith("/") else "")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    tests = tmp_path / "skellycam/tests/x"
    tests.mkdir(parents=True)
    (tests / "test_sample.py").write_text("from skellycam.core import (\n    other,\n    sample,\n)\n", encoding="utf-8")
    (tests / "test_slow.py").write_text("import pytest\npytestmark = [pytest.mark.ring_slow]\n", encoding="utf-8")
    (tests / "test_other.py").write_text("import skellycam.api.other\n", encoding="utf-8")
    return tmp_path


def commands(paths: list[str], root: Path) -> list[str]:
    return [r["command"] for r in st.select(paths, root)]


def test_the_quick_set_is_the_quick_set_of_agents_md() -> None:
    found = re.search(r"The quick set is\s*`([^`]+)`", AGENTS.read_text(encoding="utf-8"))
    assert found and found[1] == st.QUICK, "The quick set of AGENTS.md and QUICK of tools/select_tests.py differ."


def test_rows_agree_with_the_table(root: Path) -> None:
    rows = table()
    assert len(rows) == len(st.ROWS), f"The table has {len(rows)} rows and ROWS has {len(st.ROWS)}. Edit both."
    for (first, second), (name, patterns, _, _, tool_commands) in zip(rows, st.ROWS, strict=True):
        spans = set(re.findall(r"`([^`]+)`", first))
        assert spans == set(patterns), f"Row {first!r}: the table has {sorted(spans)}, ROWS has {sorted(patterns)}."
        assert table_commands(second) == set(tool_commands), (
            f"Row {first!r}: the table has {sorted(table_commands(second))}, ROWS has {sorted(tool_commands)}.")
        samples = [sample(p) for p in patterns] or [
            {"Only test files": "skellycam/tests/x/test_sample.py", "Python product code": "skellycam/core/sample.py"}[name]]
        for path in samples:
            result = st.select([path], root)
            assert name in {r["row"] for r in result}, f"Row {first!r}: the sample {path} does not match the row."
            for command in tool_commands:
                head = command.split("<")[0]
                assert any(r["command"].startswith(head) for r in result), (
                    f"Row {first!r}: the sample {path} does not give {command!r}.")


def test_docs_only(root: Path) -> None:
    paths = ["AGENTS.md", "decisions/entries/X.md", "specs/certify.md", "skellycam-docs/docs/a.mdx", "tools/x.py"]
    assert commands(paths, root) == [st.DOCS]


def test_ui_only(root: Path) -> None:
    assert commands(["skellycam-ui/src/App.tsx"], root) == [*st.UI, st.TOOLS]


def test_core_product_file(root: Path) -> None:
    assert commands(["skellycam/core/sample.py"], root) == [
        *st.UI_SUITES, st.QUICK, "uv run pytest skellycam/tests/x/test_sample.py"]


def test_a_test_file_with_a_timed_marker_needs_the_lock(root: Path) -> None:
    result = st.select(["skellycam/tests/x/test_slow.py", "skellycam/tests/x/test_other.py"], root)
    assert result[0]["command"] == "uv run pytest skellycam/tests/x/test_other.py skellycam/tests/x/test_slow.py"
    assert "exclusive test lock (markers ring_slow)" in result[0]["note"]
    assert "exclusive" not in st.select(["skellycam/tests/x/test_other.py"], root)[0]["note"]


def test_conftest(root: Path) -> None:
    assert commands(["skellycam/tests/conftest.py"], root) == [st.QUICK]
    assert commands(["tools/tests/conftest.py"], root) == [st.DOCS]


def test_pyproject(root: Path) -> None:
    assert commands(["pyproject.toml"], root) == [*st.UI_SUITES, st.QUICK]


def test_workflow(root: Path) -> None:
    assert commands([".github/workflows/test.yml"], root) == [st.QUICK]


def test_ui_and_docs_mix_runs_the_quick_set_for_the_docs(root: Path) -> None:
    result = st.select(["skellycam-ui/src/App.tsx", "decisions/README.md"], root)
    assert [r["command"] for r in result] == [*st.UI, st.QUICK]
    assert result[-1]["row"] == "Each other file"


def test_dotted_import_and_package_root(root: Path) -> None:
    assert commands(["skellycam/api/other.py"], root)[-1] == "uv run pytest skellycam/tests/x/test_other.py"
    assert st.importers(["skellycam/__init__.py"], root) == []


def test_main_prints_one_line_for_each_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert st.main([".github/workflows/test.yml"]) == 0
    assert capsys.readouterr().out == f"{st.QUICK}    # Each other file\n"
