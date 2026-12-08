"""
Small random instances and measurements for the algorithm visualizer page.

Nothing here is used by the real pages. It exists so the visualizer can
replay the scheduling and planning algorithms on instances small enough to
read, check the planner against the true optimum, and time the schedulers on
growing inputs.

Author: Ian DeGonia
"""

from __future__ import annotations

import itertools
import math
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Sequence, Tuple

from .algorithms import greedy_schedule, optimal_schedule
from .algorithms.access_gaps import nearest_distances
from .algorithms.batch_scheduler import _cost_matrix, _penalties
from .algorithms.cost import provider_lookup
from .models import Patient, Provider, Slot

Point = Tuple[float, float]

# Everything is placed around State College, PA, so distances look familiar.
CENTER = (40.7934, -77.8600)
SPECIALTIES = ["Family Medicine", "Pediatrics", "Cardiology"]
INSURANCES = ["medicare", "plan-x", "plan-y"]
START = datetime(2026, 12, 7, 8, 0)


def schedule_instance(n: int, m: int, seed: int, n_providers: int = 4):
    """Random waitlist of n patients and m open slots over the next 5 days.

    Each provider takes about 70% of the insurances and has one specialty, so
    some patient/slot pairs are infeasible, which is what makes greedy
    choices matter. Urgency follows a skewed mix (more routine than urgent).
    Returns (patients, slots, providers).
    """
    r = random.Random(seed)
    providers = [
        Provider(f"{i + 1:010d}", f"Clinic {chr(65 + i)}", False,
                 frozenset([r.choice(SPECIALTIES)]), "", "", "", "",
                 lat=CENTER[0] + r.uniform(-0.25, 0.25), lon=CENTER[1] + r.uniform(-0.3, 0.3),
                 accepted_insurance=frozenset(x for x in INSURANCES if r.random() < 0.7)
                 or frozenset([INSURANCES[0]]))
        for i in range(n_providers)]
    slots = [Slot(f"S{j + 1}", r.choice(providers).npi,
                  START + timedelta(days=r.randint(0, 4), hours=r.randint(0, 8)))
             for j in range(m)]
    slots.sort(key=lambda s: s.start)
    for j, s in enumerate(slots):               # renumber in time order
        slots[j] = Slot(f"S{j + 1}", s.npi, s.start)
    patients = [Patient(f"P{i + 1}", CENTER[0] + r.uniform(-0.3, 0.3),
                        CENTER[1] + r.uniform(-0.35, 0.35), r.choice(INSURANCES),
                        r.choice(SPECIALTIES), r.choices([1, 2, 3, 4, 5], [35, 25, 20, 12, 8])[0],
                        START + timedelta(hours=r.randint(0, 48)))
                for i in range(n)]
    return patients, slots, providers


@dataclass
class ScheduleReplay:
    cost: List[List[Optional[float]]]    # cost[i][j], None if infeasible
    penalties: List[float]               # cost of leaving patient i unscheduled
    steps: List[tuple]                   # greedy decisions in order: (i, j or None, cost)
    greedy: list                         # slot index or None per patient
    optimal: list
    greedy_total: float
    optimal_total: float


def replay_schedule(patients, slots, providers) -> ScheduleReplay:
    """Run both schedulers and keep what the page needs to draw them."""
    by_npi = provider_lookup(providers)
    cost = _cost_matrix(patients, slots, by_npi)
    penalties = _penalties(patients, slots, by_npi, cost)
    steps: List[tuple] = []
    g = greedy_schedule(patients, slots, providers, trace=steps)
    o = optimal_schedule(patients, slots, providers)
    index = {s.slot_id: j for j, s in enumerate(slots)}
    pick = lambda res: [index.get(a.slot_id) for a in res.assignments]  # noqa: E731
    return ScheduleReplay(cost, penalties, steps, pick(g), pick(o), g.total_cost, o.total_cost)


def random_points(n: int, seed: int, spread: float = 0.35) -> List[Point]:
    """n patient homes scattered around State College."""
    r = random.Random(seed)
    return [(CENTER[0] + r.uniform(-spread, spread), CENTER[1] + r.uniform(-spread * 1.3,
                                                                           spread * 1.3))
            for _ in range(n)]


def optimal_k_center(points: Sequence[Point], k: int) -> Tuple[float, Tuple[int, ...]]:
    """The exact k-center radius when centers must be patient locations,
    by trying every set of k points: O(C(n, k) * n * k).

    Only for the small instances on the visualizer page; it is there to show
    how close the farthest-first planner's radius is to the true optimum.
    The farthest-first radius is at most twice the optimum over any centers,
    and this optimum is at least that one, so the ratio shown is always <= 2.
    """
    best, best_set = math.inf, ()
    for combo in itertools.combinations(range(len(points)), k):
        r = max(nearest_distances(points, [points[i] for i in combo]))
        if r < best:
            best, best_set = r, combo
    return best, best_set


@dataclass
class Timing:
    n: int
    greedy_ms: float
    optimal_ms: float
    greedy_cost: float
    optimal_cost: float


def time_schedulers(sizes: Sequence[int], repeats: int = 3, seed: int = 7) -> List[Timing]:
    """Median running time of each scheduler for each n, with m = 2n slots.

    The median of a few runs is used so one slow run (another program
    briefly using the CPU) does not bend the curve.
    """
    out = []
    for n in sizes:
        g_ms, o_ms, g_cost, o_cost = [], [], 0.0, 0.0
        for rep in range(repeats):
            p, s, v = schedule_instance(n, 2 * n, seed * 1000 + n * 10 + rep, n_providers=10)
            t = time.perf_counter()
            g = greedy_schedule(p, s, v)
            g_ms.append((time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            o = optimal_schedule(p, s, v)
            o_ms.append((time.perf_counter() - t) * 1000)
            g_cost, o_cost = g_cost + g.total_cost, o_cost + o.total_cost
        out.append(Timing(n, sorted(g_ms)[len(g_ms) // 2], sorted(o_ms)[len(o_ms) // 2],
                          g_cost / repeats, o_cost / repeats))
    return out


def growth_exponent(sizes: Sequence[float], times: Sequence[float]) -> float:
    """Least-squares slope of log(time) against log(n).

    If time grows like c * n^a, the points lie on a line of slope a in log-log
    space, so the slope estimates the exponent a.
    """
    xs = [math.log(x) for x in sizes]
    ys = [math.log(max(t, 1e-6)) for t in times]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
