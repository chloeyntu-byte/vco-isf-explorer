"""Callable outer loop for an already configured Crescendo PopulationGenerator.

    optimizer = PopulationGenerator(variables, algorithm='random', seed=1)
    history = optimize(optimizer, make_candidate, evaluator, budget=7)

make_candidate(values, index) generates an owned Design Lab candidate and returns
(project, directory). The ISF evaluator returns the normal optimize contract.
Budget counts candidate evaluations; actual Spectre costs remain in each evidence.
L1 confirmation and loopgain comparison must decide final adoption.
"""
from isf_tool.optim.adapters import ask_tell


def optimize(optimizer, make_candidate, evaluator, *, budget=7):
    return ask_tell(optimizer, make_candidate, evaluator, budget=budget)
