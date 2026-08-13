"""Minimal in-memory Firestore stand-in for unit tests."""

from __future__ import annotations

import itertools
import uuid
from typing import Any


class FakeSnapshot:
    def __init__(self, collection_name: str, doc_id: str, data: dict[str, Any] | None, store: "FakeFirestore"):
        self._collection_name = collection_name
        self.id = doc_id
        self._data = data
        self._store = store

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> dict[str, Any] | None:
        if self._data is None:
            return None
        return dict(self._data)

    @property
    def reference(self) -> "FakeDocumentRef":
        return FakeDocumentRef(self._store, self._collection_name, self.id)


class FakeDocumentRef:
    def __init__(self, store: "FakeFirestore", collection_name: str, doc_id: str | None = None):
        self._store = store
        self._collection_name = collection_name
        self.id = doc_id or uuid.uuid4().hex

    def set(self, data: dict[str, Any]) -> None:
        self._store._ensure(self._collection_name)[self.id] = dict(data)

    def get(self) -> FakeSnapshot:
        coll = self._store._data.get(self._collection_name, {})
        raw = coll.get(self.id)
        return FakeSnapshot(self._collection_name, self.id, dict(raw) if raw is not None else None, self._store)

    def update(self, data: dict[str, Any]) -> None:
        coll = self._store._ensure(self._collection_name)
        if self.id not in coll:
            raise KeyError(f"Document {self.id} does not exist")
        coll[self.id].update(data)

    def delete(self) -> None:
        coll = self._store._data.get(self._collection_name, {})
        coll.pop(self.id, None)


class FakeQuery:
    def __init__(self, store: "FakeFirestore", collection_name: str, filters: list[tuple[str, str, Any]] | None = None):
        self._store = store
        self._collection_name = collection_name
        self._filters = filters or []

    def where(self, field: str, op: str, value: Any) -> "FakeQuery":
        return FakeQuery(self._store, self._collection_name, [*self._filters, (field, op, value)])

    def stream(self):
        coll = self._store._data.get(self._collection_name, {})
        for doc_id, data in list(coll.items()):
            if all(self._match(data, field, op, value) for field, op, value in self._filters):
                yield FakeSnapshot(self._collection_name, doc_id, dict(data), self._store)

    @staticmethod
    def _match(data: dict[str, Any], field: str, op: str, value: Any) -> bool:
        current = data.get(field)
        if op == "==":
            return current == value
        raise NotImplementedError(f"Unsupported filter op: {op}")


class FakeCollection:
    def __init__(self, store: "FakeFirestore", name: str):
        self._store = store
        self._name = name

    def document(self, doc_id: str | None = None) -> FakeDocumentRef:
        return FakeDocumentRef(self._store, self._name, doc_id)

    def stream(self):
        return FakeQuery(self._store, self._name).stream()

    def where(self, field: str, op: str, value: Any) -> FakeQuery:
        return FakeQuery(self._store, self._name, [(field, op, value)])


class FakeFirestore:
    """Enough of the Firestore client surface for bot/task CRUD tests."""

    def __init__(self) -> None:
        self._data: dict[str, dict[str, dict[str, Any]]] = {}
        self._ids = itertools.count(1)

    def _ensure(self, name: str) -> dict[str, dict[str, Any]]:
        return self._data.setdefault(name, {})

    def collection(self, name: str) -> FakeCollection:
        return FakeCollection(self, name)

    def clear(self) -> None:
        self._data.clear()
