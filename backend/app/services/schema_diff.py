"""Compare two schema snapshots and describe structural changes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.connectors.base import ColumnInfo, IndexInfo, SchemaSnapshotData

ChangeKind = Literal["added", "removed", "changed"]


@dataclass(frozen=True)
class SchemaChange:
    """One structural difference between two snapshots."""

    change_type: ChangeKind
    object_type: str
    object_ref: str
    detail: str


def _columns(table_columns: tuple[ColumnInfo, ...]) -> dict[str, ColumnInfo]:
    return {column.name: column for column in table_columns}


def _indexes(table_indexes: tuple[IndexInfo, ...]) -> dict[str, IndexInfo]:
    return {index.name: index for index in table_indexes}


def diff_snapshots(before: SchemaSnapshotData, after: SchemaSnapshotData) -> list[SchemaChange]:
    """Return added, removed and modified tables, columns and indexes."""
    changes: list[SchemaChange] = []
    for name in sorted(set(before.tables) - set(after.tables)):
        changes.append(SchemaChange("removed", "table", name, "Table is no longer present."))
    for name in sorted(set(after.tables) - set(before.tables)):
        changes.append(SchemaChange("added", "table", name, "Table was added."))

    for name in sorted(set(before.tables) & set(after.tables)):
        old_table, new_table = before.tables[name], after.tables[name]
        old_columns, new_columns = _columns(old_table.columns), _columns(new_table.columns)
        for column in sorted(set(old_columns) - set(new_columns)):
            changes.append(SchemaChange("removed", "column", f"{name}.{column}", "Column was removed."))
        for column in sorted(set(new_columns) - set(old_columns)):
            changes.append(SchemaChange("added", "column", f"{name}.{column}", "Column was added."))
        for column in sorted(set(old_columns) & set(new_columns)):
            old, new = old_columns[column], new_columns[column]
            if old.data_type != new.data_type or old.nullable != new.nullable:
                changes.append(
                    SchemaChange(
                        "changed",
                        "column",
                        f"{name}.{column}",
                        f"Type {old.data_type} -> {new.data_type}; nullable {old.nullable} -> {new.nullable}.",
                    )
                )

        old_indexes, new_indexes = _indexes(old_table.indexes), _indexes(new_table.indexes)
        for index in sorted(set(old_indexes) - set(new_indexes)):
            changes.append(SchemaChange("removed", "index", f"{name}.{index}", "Index was removed."))
        for index in sorted(set(new_indexes) - set(old_indexes)):
            changes.append(SchemaChange("added", "index", f"{name}.{index}", "Index was added."))
        for index in sorted(set(old_indexes) & set(new_indexes)):
            if old_indexes[index].columns != new_indexes[index].columns:
                changes.append(
                    SchemaChange(
                        "changed",
                        "index",
                        f"{name}.{index}",
                        "Indexed columns changed.",
                    )
                )
    return changes
