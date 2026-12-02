# PLANTS: sync for a programme that is not in config/programmes.yaml. The registry Must raise ValueError and write no registry file.
from pathlib import Path
from tests.registry_support import synced


def result(tmp_path):
    root, reg = synced(tmp_path)
    try:
        reg.sync("not-a-programme", root=root)
    except ValueError:
        return (Path(root) / "data/registry/not-a-programme.json").exists()
    return True
