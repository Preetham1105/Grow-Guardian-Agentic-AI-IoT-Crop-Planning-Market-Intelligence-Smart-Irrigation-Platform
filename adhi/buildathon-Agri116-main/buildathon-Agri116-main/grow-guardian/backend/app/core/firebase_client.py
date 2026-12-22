import copy
import json
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings


class FirebaseRTDBClient:
    """
    Firebase Realtime Database client over REST API with optional local mirror fallback
    when offline and an isolated in-memory mode for automated pytest execution.
    """

    def __init__(self, use_memory: bool = False):
        self.base_url = settings.FIREBASE_DATABASE_URL.rstrip("/")
        self.use_memory = use_memory
        self.last_firebase_ok = False
        self.last_error: Optional[str] = None
        self._memory_tree: Dict[str, Any] = {}
        self._mirror_path = Path(__file__).resolve().parents[1] / "data" / "local_rtdb_mirror.json"
        if not use_memory and self._mirror_path.exists():
            try:
                self._memory_tree = json.loads(self._mirror_path.read_text(encoding="utf-8"))
            except Exception:
                self._memory_tree = {}

    def switch_to_memory_mode(self):
        self.use_memory = True
        self._memory_tree = {}
        self.last_firebase_ok = False

    def _save_mirror(self):
        if self.use_memory:
            return
        try:
            self._mirror_path.parent.mkdir(parents=True, exist_ok=True)
            self._mirror_path.write_text(json.dumps(self._memory_tree, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _url(self, path: str) -> str:
        clean = path.strip("/")
        return f"{self.base_url}/{clean}.json" if clean else f"{self.base_url}/.json"

    def _params(self) -> Dict[str, str]:
        if settings.FIREBASE_AUTH_TOKEN.strip():
            return {"auth": settings.FIREBASE_AUTH_TOKEN.strip()}
        return {}

    def _local_get(self, path: str) -> Any:
        parts = [p for p in path.strip("/").split("/") if p]
        node: Any = self._memory_tree
        for part in parts:
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                return None
        return copy.deepcopy(node)

    def _local_set(self, path: str, value: Any) -> Any:
        parts = [p for p in path.strip("/").split("/") if p]
        if not parts:
            self._memory_tree = copy.deepcopy(value) if isinstance(value, dict) else {}
            self._save_mirror()
            return copy.deepcopy(value)
        node = self._memory_tree
        for part in parts[:-1]:
            if part not in node or not isinstance(node[part], dict):
                node[part] = {}
            node = node[part]
        if value is None:
            node.pop(parts[-1], None)
        else:
            node[parts[-1]] = copy.deepcopy(value)
        self._save_mirror()
        return copy.deepcopy(value)

    def _local_patch(self, path: str, patch_data: Dict[str, Any]) -> Dict[str, Any]:
        existing = self._local_get(path)
        merged = existing if isinstance(existing, dict) else {}
        merged.update(copy.deepcopy(patch_data))
        self._local_set(path, merged)
        return merged

    def get(self, path: str) -> Any:
        if self.use_memory:
            return self._local_get(path)
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(self._url(path), params=self._params())
                resp.raise_for_status()
                data = resp.json()
                self.last_firebase_ok = True
                self.last_error = None
                if data is not None:
                    self._local_set(path, data)
                return data
        except Exception as exc:
            self.last_firebase_ok = False
            self.last_error = f"{exc.__class__.__name__}: {exc}"
            return self._local_get(path)

    def set(self, path: str, value: Any) -> Any:
        self._local_set(path, value)
        if self.use_memory:
            return value
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.put(self._url(path), params=self._params(), json=value)
                resp.raise_for_status()
                self.last_firebase_ok = True
                self.last_error = None
                return resp.json()
        except Exception as exc:
            self.last_firebase_ok = False
            self.last_error = f"{exc.__class__.__name__}: {exc}"
            return value

    def patch(self, path: str, patch_data: Dict[str, Any]) -> Dict[str, Any]:
        merged = self._local_patch(path, patch_data)
        if self.use_memory:
            return merged
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.patch(self._url(path), params=self._params(), json=patch_data)
                resp.raise_for_status()
                self.last_firebase_ok = True
                self.last_error = None
                return merged
        except Exception as exc:
            self.last_firebase_ok = False
            self.last_error = f"{exc.__class__.__name__}: {exc}"
            return merged

    def push(self, path: str, value: Dict[str, Any]) -> str:
        key = uuid.uuid4().hex[:16]
        item = dict(value)
        item.setdefault("id", key)
        self._local_set(f"{path.strip('/')}/{key}", item)
        if self.use_memory:
            return key
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.put(self._url(f"{path.strip('/')}/{key}"), params=self._params(), json=item)
                resp.raise_for_status()
                self.last_firebase_ok = True
                self.last_error = None
        except Exception as exc:
            self.last_firebase_ok = False
            self.last_error = f"{exc.__class__.__name__}: {exc}"
        return key


rtdb = FirebaseRTDBClient()
