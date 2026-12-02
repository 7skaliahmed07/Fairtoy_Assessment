from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models as m
from ..db import is_unique_violation
from ..domain.records import OPEN_STATUSES, FlagRec, NewFlag
from .errors import FlagChanged, OpenFlagExists

_FIELDS = [f for f in FlagRec.__slots__ if f != "factory_ids"]


class FlagRepository:
    def __init__(self, db: Session):
        self.db = db

    def _records(self, rows: list[m.SupplierFlag]) -> list[FlagRec]:
        snapshots: dict[int, list[str]] = {r.id: [] for r in rows}
        if rows:
            for flag_id, factory_id in self.db.execute(
                select(m.FlagFactory.flag_id, m.FlagFactory.factory_id)
                .where(m.FlagFactory.flag_id.in_(snapshots)).order_by(m.FlagFactory.factory_id)
            ):
                snapshots[flag_id].append(factory_id)
        return [FlagRec(**{f: getattr(r, f) for f in _FIELDS}, factory_ids=tuple(snapshots[r.id])) for r in rows]

    def open_flags(self) -> list[FlagRec]:
        return self._records(list(self.db.scalars(select(m.SupplierFlag).where(m.SupplierFlag.status.in_(OPEN_STATUSES)))))

    def open_flag(self, supplier_id: str) -> FlagRec | None:
        rows = list(self.db.scalars(select(m.SupplierFlag).where(
            m.SupplierFlag.supplier_id == supplier_id, m.SupplierFlag.status.in_(OPEN_STATUSES))))
        return self._records(rows)[0] if rows else None

    def history(self, supplier_id: str) -> list[FlagRec]:
        """Every flag on the supplier, newest first."""
        return self._records(list(self.db.scalars(
            select(m.SupplierFlag).where(m.SupplierFlag.supplier_id == supplier_id)
            .order_by(m.SupplierFlag.flagged_at.desc(), m.SupplierFlag.id.desc()))))

    def create(self, flags: list[NewFlag]) -> list[FlagRec]:
        """Insert the flags and their factory snapshots in one transaction.

        Raises OpenFlagExists (and writes nothing) if any supplier already has an open flag, including one
        opened by a concurrent request a moment ago.
        """
        rows = []
        try:
            for f in flags:
                row = m.SupplierFlag(supplier_id=f.supplier_id, reason=f.reason, flagged_by_finisher_id=f.flagged_by_finisher_id,
                                     related_to_supplier_id=f.related_to_supplier_id)
                self.db.add(row)
                self.db.flush()  # assigns row.id for the snapshot
                self.db.add_all(m.FlagFactory(flag_id=row.id, factory_id=fac) for fac in f.factory_ids)
                rows.append(row)
            self.db.commit()
        except IntegrityError as e:
            self.db.rollback()
            if is_unique_violation(e, "ux_flag_active", "supplier_flag.supplier_id"):
                raise OpenFlagExists([f.supplier_id for f in flags]) from e
            raise
        return self._records(rows)

    def transition(self, flag_id: int, expect: dict, values: dict) -> FlagRec:
        """Conditional UPDATE: applies only if the flag still matches `expect`, so two concurrent clicks can't both win.

        Raises FlagChanged (and writes nothing) if it doesn't.
        """
        conds = [getattr(m.SupplierFlag, k) == v if v is not None else getattr(m.SupplierFlag, k).is_(None)
                 for k, v in expect.items()]
        row = self.db.scalars(update(m.SupplierFlag).where(m.SupplierFlag.id == flag_id, *conds)
                              .values(**values).returning(m.SupplierFlag)).one_or_none()
        if row is None:
            self.db.rollback()
            raise FlagChanged()
        self.db.commit()
        return self._records([row])[0]
