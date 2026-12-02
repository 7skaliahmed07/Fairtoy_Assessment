import uuid

from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models as m
from ..db import defer_constraints, get_meta, is_fk_violation, set_meta
from ..domain.catalogue import Catalogue, build_catalogue
from ..domain.records import FactoryRec, FinisherRec, SupplierRec
from .errors import OrphanedFlags

# Table name -> model, in delete order (children first).
TABLES = {model.__tablename__: model for model in m.CATALOGUE}


class CatalogueRepository:
    def __init__(self, db: Session):
        self.db = db

    def version(self) -> str | None:
        return get_meta(self.db.connection(), "catalogue_version")

    def is_empty(self) -> bool:
        return self.db.execute(select(m.Finisher.finisher_id).limit(1)).first() is None

    def load(self) -> Catalogue:
        db = self.db
        return build_catalogue(
            version=self.version(),
            finishers=(FinisherRec(f.finisher_id, f.name, f.hq_country) for f in db.scalars(select(m.Finisher))),
            suppliers=(SupplierRec(x.supplier_id, x.name, x.hq_country) for x in db.scalars(select(m.Supplier))),
            factories=(FactoryRec(f.factory_id, f.supplier_id, f.name, f.address_line, f.city, f.country)
                       for f in db.scalars(select(m.Factory))),
            part_names=dict(db.execute(select(m.Part.part_id, m.Part.part_name)).all()),
            toy_names=dict(db.execute(select(m.Toy.toy_id, m.Toy.name)).all()),
            part_sources=db.execute(select(m.PartSource.part_id, m.PartSource.factory_id, m.PartSource.unit_cost_cents)
                                    .order_by(m.PartSource.part_id, m.PartSource.factory_id)).all(),
            bom_lines=db.execute(select(m.BomLine.toy_id, m.BomLine.part_id, m.BomLine.quantity)
                                 .order_by(m.BomLine.toy_id, m.BomLine.part_id)).all(),
            offerings=db.execute(select(m.FinisherToy.finisher_id, m.FinisherToy.toy_id, m.FinisherToy.retail_price_cents,
                                        m.FinisherToy.units_per_year).order_by(m.FinisherToy.finisher_id)).all(),
        )

    def replace(self, rows: dict[str, list[dict]]) -> None:
        """Swap the whole catalogue in one transaction and bump catalogue_version; flags are untouched.

        Raises OrphanedFlags (and changes nothing) if a supplier that has flags is missing from `rows`.
        """
        try:
            conn = self.db.connection()
            defer_constraints(conn)  # parents are deleted and reinserted; check FKs at commit
            for name, model in TABLES.items():
                conn.execute(delete(model))
            for name, model in reversed(TABLES.items()):
                conn.execute(insert(model), rows[name])
            set_meta(conn, "catalogue_version", uuid.uuid4().hex)  # running APIs reload on their next request
            self.db.commit()
        except IntegrityError as e:
            self.db.rollback()
            if is_fk_violation(e):  # rows are validated upstream, so this can only be an orphaned flag
                raise OrphanedFlags() from e
            raise
