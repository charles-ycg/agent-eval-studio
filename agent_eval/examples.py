"""Built-in experiments for an installed wheel or a source checkout."""
from pathlib import Path

from .inputs import loads

EXAMPLES = ("handoff", "demo", "order", "swarm", "support", "retry", "team")


def load_example(name, *, lang="zh"):
    """Return new input on each call. Examples never use a network service."""
    if name not in EXAMPLES:
        raise ValueError(f"Unknown example: {name}")
    if name in ("demo", "order", "swarm", "team"):
        return loads(Path(__file__).with_name(name + ".json").read_bytes())
    if name == "handoff":
        from .handoff import dataset
        return dataset(lang=lang)
    if name == "retry":
        from .retry import dataset
    else:
        from .support import paired_runs as dataset
    return dataset()
