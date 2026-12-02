
from datetime import date

from fairtoy.analytics.database import get_analytics_engine
from fairtoy.analytics.models import (
    metadata,
    fact_supplier_risk,
    fact_toy_risk,
)
from fairtoy.db import make_engine, make_sessionmaker
from fairtoy.config import Settings
from fairtoy.repositories.catalogue import CatalogueRepository
from fairtoy.repositories.flags import FlagRepository
from fairtoy.domain.exposure import Flagged, compute_exposure


def calculate_risk():
    assessment_date = date.today()

    # Read the existing FairToy operational database.
    source_engine = make_engine(Settings())
    SessionLocal = make_sessionmaker(source_engine)

    try:
        with SessionLocal() as db:
            catalogue = CatalogueRepository(db).load()
            flags = FlagRepository(db).open_flags()

            flagged = Flagged(
                suppliers=frozenset(f.supplier_id for f in flags),
                factories=frozenset(
                    factory_id
                    for flag in flags
                    for factory_id in flag.factory_ids
                ),
            )

            exposure = compute_exposure(catalogue.graph, flagged)

            toy_records = []
            for (finisher_id, toy_id), result in exposure.items():
                toy_records.append({
                    "finisher_id": finisher_id,
                    "toy_id": toy_id,
                    "assessment_date": assessment_date,
                    "risk_status": result.status,
                    "affected_part_count": len(result.hits),
                })

            active_suppliers = {f.supplier_id for f in flags}
            supplier_records = []

            for supplier_id in catalogue.suppliers:
                factory_count = sum(
                    factory.supplier_id == supplier_id
                    for factory in catalogue.factories.values()
                )
                supplier_records.append({
                    "supplier_id": supplier_id,
                    "assessment_date": assessment_date,
                    "factory_count": factory_count,
                    "active_flag": int(supplier_id in active_suppliers),
                })

    finally:
        source_engine.dispose()

    # Save risk snapshots in the analytical database.
    analytics_engine = get_analytics_engine()

    try:
        metadata.create_all(analytics_engine)

        with analytics_engine.begin() as connection:
            for table, records in (
                (fact_toy_risk, toy_records),
                (fact_supplier_risk, supplier_records),
            ):
                if records:
                    for record in records:
                        conditions = [
                            table.c[column] == record[column]
                            for column in (
                                ("finisher_id", "toy_id", "assessment_date")
                                if table is fact_toy_risk
                                else ("supplier_id", "assessment_date")
                            )
                        ]

                        existing = connection.execute(
                            table.select().where(*conditions)
                        ).first()

                        if existing:
                            connection.execute(
                                table.update()
                                .where(*conditions)
                                .values(**record)
                            )
                        else:
                            connection.execute(table.insert().values(**record))

        print(f"Assessment date: {assessment_date}")
        print(f"Active supplier flags: {len(flags)}")
        print(f"Toy risk records: {len(toy_records)}")
        print(f"Supplier risk records: {len(supplier_records)}")

    finally:
        analytics_engine.dispose()


if __name__ == "__main__":
    calculate_risk()
