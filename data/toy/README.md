# Toy example (report Section 5)

Two clinics, one 09:00 slot each, two patients living next to Clinic A.

| | Clinic A (A1) | Clinic B (B1), 9.992 km east |
|---|---|---|
| P1 — Medicare, urgency 3 (w = 4) | cost 0 | cost 0.5 · 9.992 = 4.996 |
| P2 — plan-x, urgency 1 (w = 1) | cost 0 | infeasible (B does not take plan-x) |

All waits are 0, so H = 0 and D = 9.992 km
(haversine of a 0.1187° longitude step at latitude 40.7934°).
Penalties: π(P1) = 4·(0+24) + 0.5·9.992 = 100.996, π(P2) = 1·24 + 4.996 = 28.996.

* **Greedy** serves P1 first (higher urgency): P1 → A1 (cost 0). P2 has no
  free feasible slot → unscheduled (28.996). Total = 28.996.
* **Optimal** (Hungarian): P1 → B1 (4.996), P2 → A1 (0). Total = 4.996, and
  both patients are seen.

`tests/test_batch_scheduler.py::test_toy_example_matches_hand_trace` checks
these numbers.
