"""Generalized 3D FEA Dual-Solver (PyniteFEA + OpenSeesPy) operating on StructModel IR."""

from .dual_solver import SolverResults, run_dual_solver

__all__ = ["SolverResults", "run_dual_solver"]
