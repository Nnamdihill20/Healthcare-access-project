"""
Verification: batch scheduling.

1. The toy example in data/toy reproduces the hand trace in data/toy/README.md.
2. hungarian() equals brute force over all assignments on random matrices.
3. optimal_schedule() equals brute force over all schedules on random
   instances, never double-books a slot, and is never worse than greedy.

Author: Ian DeGonia
"""

import itertools
import random
from datetime import datetime, timedelta

import pytest

from healthcare_access.algorithms import greedy_schedule, hungarian, optimal_schedule
from healthcare_access.algorithms.batch_scheduler import _cost_matrix, _penalties
from healthcare_access.algorithms.cost import provider_lookup
from healthcare_access.data_loader import load_patients, load_providers, load_slots, toy_path
from healthcare_access.models import Patient, Provider, Slot


def test_toy_example_matches_hand_trace():
    providers = load_providers(toy_path("providers.csv"))
    slots = load_slots(toy_path("slots.csv"))
    patients = load_patients(toy_path("patients.csv"))

    greedy = greedy_schedule(patients, slots, providers)
    optimal = optimal_schedule(patients, slots, providers)

    g = {a.patient_id: a.slot_id for a in greedy.assignments}
    o = {a.patient_id: a.slot_id for a in optimal.assignments}
    assert g == {"P1": "A1", "P2": None}
    assert o == {"P1": "B1", "P2": "A1"}

    d = 9.992    # km between the clinics, see data/toy/README.md
    assert greedy.total_cost == pytest.approx(24 + 0.5 * d, abs=1e-3)
    assert optimal.total_cost == pytest.approx(0.5 * d, abs=1e-3)


def _brute_assignment(a):
    n, m = len(a), len(a[0])
    return min(sum(a[i][cols[i]] for i in range(n))
               for cols in itertools.permutations(range(m), n))


@pytest.mark.parametrize("seed", range(40))
def test_hungarian_matches_brute_force(seed):
    rng = random.Random(seed)
    n = rng.randint(1, 5)
    m = rng.randint(n, 6)
    a = [[rng.randint(0, 20) for _ in range(m)] for _ in range(n)]
    cols = hungarian(a)
    assert len(set(cols)) == n
    assert sum(a[i][cols[i]] for i in range(n)) == _brute_assignment(a)


def _random_instance(rng):
    t0 = datetime(2026, 12, 7, 8, 0)
    specs = ["Family Medicine", "Pediatrics"]
    ins = ["medicare", "plan-x"]
    providers = [Provider(f"{i:010d}", f"V{i}", False, frozenset([rng.choice(specs)]),
                          "", "", "", "", lat=40 + rng.random() * 0.2, lon=-77 - rng.random() * 0.2,
                          accepted_insurance=frozenset(x for x in ins if rng.random() < 0.7))
                 for i in range(3)]
    slots = [Slot(f"S{j}", rng.choice(providers).npi, t0 + timedelta(hours=rng.randint(0, 30)))
             for j in range(rng.randint(1, 5))]
    patients = [Patient(f"P{i}", 40 + rng.random() * 0.2, -77 - rng.random() * 0.2,
                        rng.choice(ins), rng.choice(specs + [None]), rng.randint(1, 5),
                        t0 + timedelta(hours=rng.randint(0, 12)))
                for i in range(rng.randint(1, 4))]
    return patients, slots, providers


def _brute_schedule(patients, slots, providers):
    by = provider_lookup(providers)
    cost = _cost_matrix(patients, slots, by)
    pen = _penalties(patients, slots, by, cost)
    best = float("inf")
    options = [None] + list(range(len(slots)))
    for choice in itertools.product(options, repeat=len(patients)):
        used = [j for j in choice if j is not None]
        if len(used) != len(set(used)):
            continue
        if any(j is not None and cost[i][j] is None for i, j in enumerate(choice)):
            continue
        best = min(best, sum(pen[i] if j is None else cost[i][j] for i, j in enumerate(choice)))
    return best


@pytest.mark.parametrize("seed", range(60))
def test_optimal_matches_brute_force_and_beats_greedy(seed):
    patients, slots, providers = _random_instance(random.Random(seed))
    opt = optimal_schedule(patients, slots, providers)
    gr = greedy_schedule(patients, slots, providers)

    assert opt.total_cost == pytest.approx(_brute_schedule(patients, slots, providers))
    assert opt.total_cost <= gr.total_cost + 1e-9
    for res in (opt, gr):
        used = [a.slot_id for a in res.scheduled]
        assert len(used) == len(set(used))            # no slot double-booked


def test_empty_inputs():
    assert optimal_schedule([], [], []).total_cost == 0
    assert hungarian([]) == []
