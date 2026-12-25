"""Multi-configuration execution."""
from copy import deepcopy
from itertools import product

from .inputs import validate_json

# Preserve the original public import paths.
from .reporting import experiment as experiment, prepare as prepare
from .runner import run_cases


def configurations(models, prompts, versions):
    """Cartesian product in caller order, with the first cell as baseline."""
    axes = [list(seq) if not isinstance(seq, str) else [seq]
            for seq in (models, prompts, versions)]
    validate_json(axes)
    if any(not axis or any(not isinstance(v, str) or not v.strip() for v in axis)
           or len(set(axis)) != len(axis) for axis in axes):
        raise ValueError("实验维度需要非空且不重复的字符串")
    return [dict(name=f"run-{i:02}", model=m, prompt=p, version=v)
            for i, (m, p, v) in enumerate(product(*axes), 1)]


def run_matrix(scenarios, factory, *, models, prompts, versions, repeats=1):
    """Run Python adapters. The caller decides how to resolve each configuration."""
    scenarios = list(scenarios)
    variants = []
    for config in configurations(models, prompts, versions):
        cases = run_cases(scenarios, lambda session: factory(deepcopy(config), session),
                          repeats=repeats)
        variants.append({**config, "cases": cases})
    return {"variants": variants}
