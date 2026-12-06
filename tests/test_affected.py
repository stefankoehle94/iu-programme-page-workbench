"""tests/affected.py: the dev loop picks the tests a change can affect."""
from tests.affected import affected, main


def test_a_module_selects_its_tests_and_the_tests_of_its_importers():
    picked = affected(["pipeline/build/loop_diagram.py"])
    assert "tests/test_loop_steps.py" in picked
    assert "tests/test_util.py" not in picked


def test_a_shared_helper_reaches_far():
    picked = affected(["pipeline/util.py"])
    assert {"tests/test_util.py", "tests/test_loop_steps.py"} <= set(picked)


def test_a_config_file_selects_tests_that_name_it():
    assert "tests/test_how_it_works_routes.py" in affected(["config/build.yaml"])


DOC = "docs/" + "_".join(["HANDOFF", "2026-12-06"]) + ".md"     # built, so this file does not name it


def test_plant_a_doc_nobody_reads_selects_nothing(capsys):
    assert affected([DOC]) == []
    assert main(["--list", DOC]) == 0
    assert "nothing to run" in capsys.readouterr().out


def test_list_mode_prints_without_running(capsys):
    assert main(["--list", "pipeline/build/loop_diagram.py"]) == 0
    assert "tests/test_loop_steps.py" in capsys.readouterr().out
