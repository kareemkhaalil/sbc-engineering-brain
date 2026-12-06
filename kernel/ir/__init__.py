"""Canonical Structural Intermediate Representation (IR), validators, store, and adapters."""

from .schema import (
    AreaLoad,
    DesignGroup,
    LoadAssignment,
    LoadCase,
    LoadCombination,
    MaterialSpec,
    Member1D,
    MemberDistributedLoad,
    MemberPointLoad,
    MemberReleases,
    NodalLoad,
    Node3D,
    SectionSpec,
    Shell2D,
    SiteContext,
    StiffnessModifiers,
    StructModel,
    SupportSpec,
)
from .validators import ValidationReport, validate_analysis_readiness, validate_topology
from .store import ModelStore
from .adapters import load_legacy_project_to_ir

__all__ = [
    "SiteContext",
    "StiffnessModifiers",
    "MaterialSpec",
    "SectionSpec",
    "Node3D",
    "MemberReleases",
    "Member1D",
    "DesignGroup",
    "Shell2D",
    "SupportSpec",
    "LoadCase",
    "NodalLoad",
    "MemberDistributedLoad",
    "MemberPointLoad",
    "AreaLoad",
    "LoadAssignment",
    "LoadCombination",
    "StructModel",
    "ValidationReport",
    "validate_topology",
    "validate_analysis_readiness",
    "ModelStore",
    "load_legacy_project_to_ir",
]
