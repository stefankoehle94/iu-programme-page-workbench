"""The overview diagram: which agent does what, where code checks, where Stefan decides."""
import yaml
from pathlib import Path

from app.workflow import load_steps, pipeline_dot

ROOT = Path(__file__).parent.parent
MODELS = yaml.safe_load((ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))["agents"]


def dot():
    return pipeline_dot(load_steps(), MODELS)


def test_is_graphviz_digraph():
    d = dot()
    assert d.strip().startswith("digraph") and d.strip().endswith("}")


def test_every_step_is_a_cluster():
    d = dot()
    for s in load_steps():
        assert s["name"] in d


def test_agents_show_their_model():
    d = dot()
    for agent in ("extractor", "writer", "judge", "reviser"):
        assert MODELS[agent] in d


def test_human_gates_are_marked():
    d = dot()
    assert d.count("Stefan") >= 4          # facts review, keywords, page approval, A/B winner


def test_unbuilt_steps_are_dashed_and_built_are_not():
    steps = load_steps()
    built = [{**s, "built": True} for s in steps]
    assert "dashed" in pipeline_dot(steps, MODELS)
    assert "style=dashed" not in pipeline_dot(built, MODELS).split("legend")[0]


def test_learning_loop_goes_back_to_writing():
    assert "constraint=false" in dot()
