"""
Batch appointment scheduling for a waitlist.

Problem
-------
Input : patients P = {p_1..p_n}; open slots S = {s_1..s_m}; providers V;
        the cost c(p, s) from cost.py (+∞ when infeasible).
Output: an assignment x : P -> S ∪ {⊥} (⊥ = left unscheduled) such that no two
        patients share a slot, minimizing

            Σ_{p : x(p) ≠ ⊥} c(p, x(p))  +  Σ_{p : x(p) = ⊥} π(p)

        where the unscheduled penalty is

            π(p) = w(p.urgency) · (H + 24) + λ · D

        with H the largest wait (hours) and D the largest travel distance (km)
        over all feasible pairs in the instance. For every feasible s,
        c(p, s) ≤ w·H + λ·D < π(p), so scheduling p is always cheaper than
        leaving p out when a free feasible slot exists, and leaving out an
        urgent patient costs more than leaving out a routine one.

Two algorithms are provided.

1. greedy_schedule  (baseline)
   Order patients by (urgency desc, earliest asc, id). Each patient in turn
   takes the cheapest feasible slot still free, or ⊥.
   Time  O(n log n + n·m), space O(n + m).
   Not optimal: an early patient can take the only slot a later patient could
   use while having a nearly-as-good alternative (tests/test_batch_scheduler.py
   contains such an instance).

2. optimal_schedule  (Hungarian algorithm, Kuhn–Munkres with potentials)
   Reduction to the rectangular assignment problem: build an n × (m + n) cost
   matrix A with
       A[i][j]     = c(p_i, s_j)   for j ≤ m   (BIG if infeasible)
       A[i][m + t] = π(p_i)        for t = 1..n (n dummy "unscheduled" columns)
   A perfect matching of rows always exists through the dummy columns, and a
   minimum-cost row-perfect matching of A is exactly an optimal x: real column
   j ↔ x(p_i) = s_j, dummy column ↔ x(p_i) = ⊥. BIG exceeds Σπ, so no optimal
   matching uses an infeasible cell.

   The Hungarian method maintains dual potentials u (rows), v (columns) with
   u_i + v_j ≤ A[i][j] for all i, j, and only matches along tight edges
   (u_i + v_j = A[i][j]). Each phase adds one row by a Dijkstra-like search for
   a shortest augmenting path in reduced costs. On termination the matching is
   perfect on rows and complementary slackness holds, so by LP duality it is
   optimal.
   Time  O(n² (m + n)), space O(n (m + n)).

Author: Ian DeGonia
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from ..models import Assignment, Patient, Provider, Slot
from .cost import KM_WEIGHT, pair_cost, provider_lookup, travel_km, urgency_weight, wait_hours


@dataclass
class ScheduleResult:
    assignments: List[Assignment]
    total_cost: float

    @property
    def scheduled(self) -> List[Assignment]:
        return [a for a in self.assignments if a.slot_id is not None]

    @property
    def unscheduled(self) -> List[Assignment]:
        return [a for a in self.assignments if a.slot_id is None]


# Shared preprocessing

def _cost_matrix(patients: Sequence[Patient], slots: Sequence[Slot],
                 providers: Dict[str, Provider]) -> List[List[Optional[float]]]:
    """C[i][j] = c(p_i, s_j) or None. O(n·m)."""
    return [[pair_cost(p, s, providers[s.npi]) if s.npi in providers else None
             for s in slots] for p in patients]


def _penalties(patients: Sequence[Patient], slots: Sequence[Slot],
               providers: Dict[str, Provider],
               cost: List[List[Optional[float]]]) -> List[float]:
    """π(p) for every patient, from H and D over feasible pairs. O(n·m)."""
    # H and D from the module docstring: the largest wait and distance over all
    # feasible patient/slot pairs in this instance.
    h_max = 0.0
    d_max = 0.0
    for i, p in enumerate(patients):
        for j, s in enumerate(slots):
            if cost[i][j] is not None:
                h_max = max(h_max, wait_hours(p, s))
                d_max = max(d_max, travel_km(p, providers[s.npi]))
    return [urgency_weight(p.urgency) * (h_max + 24.0) + KM_WEIGHT * d_max for p in patients]


def _build_result(patients, slots, providers, cost, penalties, choice) -> ScheduleResult:
    """choice[i] = slot index or None."""
    out: List[Assignment] = []
    total = 0.0
    for i, p in enumerate(patients):
        j = choice[i]
        if j is None:
            out.append(Assignment(p.patient_id, None, None, 0.0, 0.0, penalties[i]))
            total += penalties[i]
        else:
            s = slots[j]
            v = providers[s.npi]
            c = cost[i][j]
            out.append(Assignment(p.patient_id, s.slot_id, s.npi,
                                  wait_hours(p, s), travel_km(p, v), c))
            total += c
    return ScheduleResult(out, total)


# 1. Greedy baseline

def greedy_schedule(patients: Sequence[Patient], slots: Sequence[Slot],
                    providers: Sequence[Provider],
                    trace: Optional[List[tuple]] = None) -> ScheduleResult:
    """Baseline: most urgent patient first, each takes their cheapest free slot.

    If ``trace`` is a list, one (patient index, slot index or None, cost or
    None) tuple is appended per decision, in the order the decisions are made.
    The algorithm visualizer uses this to replay the run step by step.
    """
    by_npi = provider_lookup(providers)
    cost = _cost_matrix(patients, slots, by_npi)
    penalties = _penalties(patients, slots, by_npi, cost)

    # Urgency first, then whoever has been available longest, then ID so ties
    # always break the same way.
    order = sorted(range(len(patients)),
                   key=lambda i: (-patients[i].urgency, patients[i].earliest,
                                  patients[i].patient_id))
    # taken[j] is True once slot j has been given out.
    taken = [False] * len(slots)
    choice: List[Optional[int]] = [None] * len(patients)

    for i in order:
        # Scan this patient's row for the cheapest feasible slot nobody has taken.
        best_j, best_c = None, None
        for j, c in enumerate(cost[i]):
            if c is not None and not taken[j] and (best_c is None or c < best_c):
                best_j, best_c = j, c
        if best_j is not None:
            taken[best_j] = True
            choice[i] = best_j
        if trace is not None:
            trace.append((i, best_j, best_c))

    return _build_result(patients, slots, by_npi, cost, penalties, choice)


# 2. Optimal: Hungarian algorithm

def hungarian(a: List[List[float]]) -> List[int]:
    """Minimum-cost assignment of every row of an n × m matrix (n ≤ m).

    Returns ``col_of_row`` with col_of_row[i] = column matched to row i.
    Implementation of the O(n² m) shortest-augmenting-path form; arrays are
    1-indexed internally, index 0 is a sentinel column.
    """
    n = len(a)
    if n == 0:
        return []
    m = len(a[0])
    if m < n:
        raise ValueError("hungarian() needs at least as many columns as rows")

    inf = float("inf")
    u = [0.0] * (n + 1)          # row potentials
    v = [0.0] * (m + 1)          # column potentials
    row_of_col = [0] * (m + 1)   # row_of_col[j] = row matched to column j (0 = free)
    way = [0] * (m + 1)          # predecessor column on the augmenting path

    # One phase per row: add row i to the matching without breaking optimality
    # of the rows already matched.
    for i in range(1, n + 1):
        row_of_col[0] = i        # start the search from the new row via sentinel
        j0 = 0
        min_slack = [inf] * (m + 1)   # smallest reduced cost seen to reach each column
        used = [False] * (m + 1)       # columns already in the search tree this phase
        while True:
            used[j0] = True
            i0 = row_of_col[j0]
            delta = inf
            j1 = 0
            row = a[i0 - 1]
            ui0 = u[i0]
            # Dijkstra-style step: relax every column not yet in the tree from row i0
            # and pick the one with the smallest slack to add next.
            for j in range(1, m + 1):
                if not used[j]:
                    cur = row[j - 1] - ui0 - v[j]       # reduced cost
                    if cur < min_slack[j]:
                        min_slack[j] = cur
                        way[j] = j0
                    if min_slack[j] < delta:
                        delta = min_slack[j]
                        j1 = j
            # Shift potentials so at least one new edge becomes tight while
            # every matched edge stays tight and all reduced costs stay ≥ 0.
            for j in range(m + 1):
                if used[j]:
                    u[row_of_col[j]] += delta
                    v[j] -= delta
                else:
                    min_slack[j] -= delta
            j0 = j1
            if row_of_col[j0] == 0:      # reached a free column: augment
                break
        while True:                      # flip the augmenting path
            j1 = way[j0]
            row_of_col[j0] = row_of_col[j1]
            j0 = j1
            if j0 == 0:
                break

    # Convert to 0-indexed row -> column for the caller.
    col_of_row = [0] * n
    for j in range(1, m + 1):
        if row_of_col[j]:
            col_of_row[row_of_col[j] - 1] = j - 1
    return col_of_row


def optimal_schedule(patients: Sequence[Patient], slots: Sequence[Slot],
                     providers: Sequence[Provider]) -> ScheduleResult:
    """Minimum total cost schedule via the reduction in the module docstring."""
    by_npi = provider_lookup(providers)
    n, m = len(patients), len(slots)
    if n == 0:
        return ScheduleResult([], 0.0)

    cost = _cost_matrix(patients, slots, by_npi)
    penalties = _penalties(patients, slots, by_npi, cost)
    # Infeasible cells need a finite cost for the algorithm's arithmetic. Any
    # value above the sum of all penalties works: leaving everyone unscheduled
    # already costs less than one infeasible cell, so none is ever chosen.
    big = sum(penalties) + 1.0   # larger than any assignment using only feasible cells

    # Row i: the real slots, then n copies of patient i's penalty (the dummy
    # "unscheduled" columns). n copies so every patient could be unscheduled at once.
    matrix = [[(c if c is not None else big) for c in cost[i]] + [penalties[i]] * n
              for i in range(n)]
    col_of_row = hungarian(matrix)
    # Any column index past the real slots is a dummy column, i.e. unscheduled.
    choice = [j if j < m else None for j in col_of_row]
    return _build_result(patients, slots, by_npi, cost, penalties, choice)
