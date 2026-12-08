# Healthcare Access Project — Report

**Team:** Ian DeGonia, Ethan Lawrence, Nnamdi Hill
**Repository:** https://github.com/Nnamdihill20/Healthcare-access-project

---

## 1. Description of the Project (5%)

_State the objectives: the specific access or affordability problem, who the
decision-maker is, and what the system lets them decide._

## 2. Significance of the Project (5%)

_Why the problem matters (cite data), and what is new in this approach compared
with existing tools or naive methods._

## 3. Code Structure (5%)

_Directory tree, the role of each module, and how data moves from input
through the algorithms to the interface. A module dependency diagram is useful
here._

## 4. Description of Algorithms (15%)

_For each algorithm: problem definition (formal input and output), design
with pseudocode and correctness argument, and time/space complexity with its
derivation. The module docstrings in `src/healthcare_access/algorithms/`
contain all three and can be expanded here._

### 4.1 Cost model (`cost.py`)
### 4.2 k-nearest in-network providers (`provider_search.py`)
### 4.3 Greedy waitlist scheduling (`batch_scheduler.greedy_schedule`)
### 4.4 Optimal waitlist scheduling — Hungarian algorithm (`batch_scheduler.optimal_schedule`)
### 4.5 Access-gap planning — farthest-first k-center (`access_gaps.py`)

## 5. Verification of Algorithms (5%)

### 5.1 Manual verification on toy examples

_For each core algorithm: a small input, a step-by-step hand trace, and the
expected output. The scheduling trace is in `data/toy/README.md`; the k-center
trace is `tests/test_access_gaps.py::test_hand_example`._

### 5.2 Verification through code execution

_Run the same toy inputs through the implementation (`pytest`) and show that
the outputs match the hand traces. Include the test output._

## 6. Execution Results and Analysis (15%)

### 6.1 Results
_Tables and charts from runs on realistic data._

### 6.2 Effectiveness
_Compare against a baseline (e.g. greedy or brute force) on quality and
runtime._

### 6.3 Strengths and weaknesses

### 6.4 Implications for the operational scenario

## 7. Conclusions (5%)

_Findings, challenges, and which course topics were applied and where._

## 8. AI Usage (5%)

_To be written by Ian DeGonia._

## References
