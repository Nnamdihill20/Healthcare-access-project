"""
Algorithms of the Healthcare Access Project.

Module            Problem                                     Time
----------------  ------------------------------------------  ----------------------
geo               great-circle distance                       O(1)
cost              patient–slot cost model                     O(1) per pair
provider_search   k nearest in-network providers              O(n log k)
batch_scheduler   waitlist -> open slots, greedy baseline      O(n log n + n·m)
                  waitlist -> open slots, optimal (Hungarian)  O(n² (m + n))
access_gaps       k new clinic sites (2-approx k-center)      O(n (|E| + k))

Each module's docstring gives the formal input/output, the design with its
correctness argument, and the complexity derivation.

Author: Ian DeGonia
"""

from .access_gaps import GapPlan, farthest_first
from .batch_scheduler import ScheduleResult, greedy_schedule, hungarian, optimal_schedule
from .cost import KM_WEIGHT, pair_cost, urgency_weight
from .geo import haversine_km
from .provider_search import SearchResult, rank_providers

__all__ = [
    "GapPlan", "farthest_first",
    "ScheduleResult", "greedy_schedule", "hungarian", "optimal_schedule",
    "KM_WEIGHT", "pair_cost", "urgency_weight",
    "haversine_km",
    "SearchResult", "rank_providers",
]
