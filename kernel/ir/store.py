"""Stateful, versioned ModelStore with in-memory and disk JSON persistence."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .schema import StructModel
from .validators import validate_topology


class ModelStore:
    """Versioned repository of StructModel snapshots with immutable commit/rollback history."""

    def __init__(self, storage_dir: Optional[Path] = None) -> None:
        self.storage_dir = Path(storage_dir) if storage_dir is not None else None
        self._models: dict[str, dict[int, StructModel]] = {}
        self._history: dict[str, list[dict[str, Any]]] = {}
        if self.storage_dir is not None:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            self._load_existing_from_disk()

    def _load_existing_from_disk(self) -> None:
        if self.storage_dir is None:
            return
        for sub in sorted(self.storage_dir.iterdir()):
            if not sub.is_dir():
                continue
            hist_file = sub / "history.json"
            if hist_file.exists():
                self._history[sub.name] = json.loads(hist_file.read_text(encoding="utf-8"))
            versions: dict[int, StructModel] = {}
            for vf in sorted(sub.glob("v*.json")):
                stem = vf.stem.lstrip("v")
                if stem.isdigit():
                    vnum = int(stem)
                    versions[vnum] = StructModel.model_validate_json(vf.read_text(encoding="utf-8"))
            if versions:
                self._models[sub.name] = versions

    @staticmethod
    def _counts_for(model: StructModel) -> dict[str, Any]:
        role_counts = dict(Counter(m.role for m in model.members.values()))
        return {
            "nodes": len(model.nodes),
            "members": len(model.members),
            "members_by_role": role_counts,
            "shells": len(model.shells),
            "supports": len(model.supports),
            "materials": len(model.materials),
            "sections": len(model.sections),
            "load_cases": len(model.load_cases),
            "loads": len(model.loads),
            "combinations": len(model.combinations),
        }

    def _save_snapshot(self, model: StructModel, note: str) -> None:
        mid = model.model_id
        ver = model.version
        entry = {
            "version": ver,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "note": note,
            "counts": self._counts_for(model),
        }
        self._models.setdefault(mid, {})[ver] = model.model_copy(deep=True)
        self._history.setdefault(mid, []).append(entry)

        if self.storage_dir is not None:
            mdir = self.storage_dir / mid
            mdir.mkdir(parents=True, exist_ok=True)
            (mdir / f"v{ver}.json").write_text(
                model.model_dump_json(indent=2), encoding="utf-8"
            )
            (mdir / "history.json").write_text(
                json.dumps(self._history[mid], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def create(self, model: StructModel, note: str = "initial") -> StructModel:
        if model.model_id in self._models:
            raise ValueError(f"Model '{model.model_id}' already exists in store.")
        v1 = model.model_copy(deep=True)
        v1.version = 1
        self._save_snapshot(v1, note)
        return v1.model_copy(deep=True)

    def get(self, model_id: str, version: Optional[int] = None) -> StructModel:
        if model_id not in self._models or not self._models[model_id]:
            raise KeyError(f"Model '{model_id}' not found in store.")
        versions = self._models[model_id]
        target_v = max(versions.keys()) if version is None else version
        if target_v not in versions:
            raise KeyError(f"Version v{target_v} not found for model '{model_id}'.")
        return versions[target_v].model_copy(deep=True)

    def commit(self, model: StructModel, note: str = "") -> StructModel:
        mid = model.model_id
        if mid not in self._models or not self._models[mid]:
            return self.create(model, note=note or "initial")
        latest_v = max(self._models[mid].keys())
        next_model = model.model_copy(deep=True)
        next_model.version = latest_v + 1
        self._save_snapshot(next_model, note or f"commit v{next_model.version}")
        return next_model.model_copy(deep=True)

    def rollback(self, model_id: str, target_version: int, note: str = "") -> StructModel:
        target = self.get(model_id, version=target_version)
        latest_v = max(self._models[model_id].keys())
        restored = target.model_copy(deep=True)
        restored.version = latest_v + 1
        msg = note or f"rollback to v{target_version}"
        self._save_snapshot(restored, msg)
        return restored.model_copy(deep=True)

    def history(self, model_id: str) -> list[dict[str, Any]]:
        if model_id not in self._history:
            raise KeyError(f"Model '{model_id}' not found in store.")
        return [dict(item) for item in self._history[model_id]]

    def list_models(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for mid in sorted(self._models.keys()):
            latest_v = max(self._models[mid].keys())
            m = self._models[mid][latest_v]
            out.append(
                {
                    "model_id": mid,
                    "name": m.name,
                    "latest_version": latest_v,
                    "code_standard": m.code_standard,
                    "counts": self._counts_for(m),
                }
            )
        return out

    def summary(self, model_id: str, version: Optional[int] = None) -> dict[str, Any]:
        """Return a token-efficient architectural & topological summary without raw node dumps."""
        m = self.get(model_id, version=version)
        topo = validate_topology(m)
        return {
            "model_id": m.model_id,
            "name": m.name,
            "version": m.version,
            "units": m.units,
            "code_standard": m.code_standard,
            "site": m.site.model_dump(exclude_none=True),
            "bounding_box_m": m.bounding_box_m(),
            "counts": self._counts_for(m),
            "materials": {
                k: {"kind": v.kind, "E_MPa": v.E_MPa, "Fy_MPa": v.Fy_MPa, "fc_MPa": v.fc_MPa}
                for k, v in m.materials.items()
            },
            "sections": {
                k: {"kind": v.kind, "profile_name": v.profile_name, "width_mm": v.width_mm, "depth_mm": v.depth_mm}
                for k, v in m.sections.items()
            },
            "load_cases": {k: v.category for k, v in m.load_cases.items()},
            "policy_rules": list(m.policy_rules),
            "topology_valid": topo.passed,
            "topology_errors": topo.errors,
        }
