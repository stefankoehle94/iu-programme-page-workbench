# PLANTS: a page that was built, then switched off. record_builds Must set its build to None (built only when the switch is on); keeping the old build is the error.
from tests.registry_support import synced, ID1, TSLUG
from tests.test_phase5_offline import EchoRunner


def result(tmp_path):
    from pipeline.build.command import build_tree
    root, reg = synced(tmp_path)
    build_tree(TSLUG, EchoRunner(), root=root)
    reg.record_builds(TSLUG, root=root)
    assert reg.get(ID1, root=root)["build"] is not None     # setup: it was built
    reg.set_switch(ID1, False, "off again", root=root)
    reg.record_builds(TSLUG, root=root)
    return reg.get(ID1, root=root)["build"] is not None
