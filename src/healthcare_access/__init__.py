"""
healthcare_access
=================

Core package for the Healthcare Access Project.

Sub-modules
-----------
models           Provider, Patient, Slot, Assignment
algorithms       distance, cost model, provider search, scheduling, access gaps
sources          live public data (NPI Registry, CMS, insurer directories, Census)
pipeline         live provider lookup combining the sources
data_loader      validated CSV input for clinic data
dataset_scanner  CSV profiling
ui               helpers shared by the Streamlit pages

Author: Ian DeGonia
"""

__version__ = "0.1.0"
