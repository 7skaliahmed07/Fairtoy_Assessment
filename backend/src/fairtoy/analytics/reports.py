
from sqlalchemy import case, func, select

from .database import get_analytics_engine
from .models import (
    dim_supplier,
    dim_toy,
    fact_supplier_risk,
    fact_toy_risk,
)


def get_analytics_reports():
    engine = get_analytics_engine()

    try:
        with engine.connect() as connection:

            # 1. Supplier risk report
            supplier_query = (
                select(
                    dim_supplier.c.supplier_id,
                    dim_supplier.c.name.label("supplier_name"),
                    dim_supplier.c.hq_country,
                    fact_supplier_risk.c.assessment_date,
                    fact_supplier_risk.c.factory_count,
                    fact_supplier_risk.c.active_flag,
                )
                .join(
                    fact_supplier_risk,
                    dim_supplier.c.supplier_id
                    == fact_supplier_risk.c.supplier_id,
                )
                .order_by(dim_supplier.c.name)
            )

            supplier_risk = [
                dict(row)
                for row in connection.execute(supplier_query).mappings()
            ]

            # 2. Toy risk report
            toy_query = (
                select(
                    fact_toy_risk.c.finisher_id,
                    fact_toy_risk.c.toy_id,
                    dim_toy.c.name.label("toy_name"),
                    fact_toy_risk.c.assessment_date,
                    fact_toy_risk.c.risk_status,
                    fact_toy_risk.c.affected_part_count,
                )
                .join(
                    dim_toy,
                    fact_toy_risk.c.toy_id == dim_toy.c.toy_id,
                )
                .order_by(dim_toy.c.name)
            )

            toy_risk = [
                dict(row)
                for row in connection.execute(toy_query).mappings()
            ]

            # 3. Historical toy and supplier risk trends
            toy_trend_query = (
                select(
                    fact_toy_risk.c.assessment_date,
                    func.count().label("total_toys"),
                    func.sum(
                        case(
                            (fact_toy_risk.c.risk_status == "CLEAR", 1),
                            else_=0,
                        )
                    ).label("clear_toys"),
                    func.sum(
                        case(
                            (fact_toy_risk.c.risk_status == "POSSIBLE", 1),
                            else_=0,
                        )
                    ).label("possible_toys"),
                    func.sum(
                        case(
                            (fact_toy_risk.c.risk_status == "CONFIRMED", 1),
                            else_=0,
                        )
                    ).label("confirmed_toys"),
                )
                .group_by(fact_toy_risk.c.assessment_date)
            )

            supplier_trend_query = (
                select(
                    fact_supplier_risk.c.assessment_date,
                    func.sum(fact_supplier_risk.c.active_flag).label(
                        "active_suppliers"
                    ),
                )
                .group_by(fact_supplier_risk.c.assessment_date)
            )

            trends = {}

            for row in connection.execute(toy_trend_query).mappings():
                trends[row["assessment_date"]] = {
                    "assessment_date": row["assessment_date"],
                    "total_toys": row["total_toys"],
                    "clear_toys": row["clear_toys"],
                    "possible_toys": row["possible_toys"],
                    "confirmed_toys": row["confirmed_toys"],
                    "active_suppliers": 0,
                }

            for row in connection.execute(supplier_trend_query).mappings():
                if row["assessment_date"] not in trends:
                    trends[row["assessment_date"]] = {
                        "assessment_date": row["assessment_date"],
                        "total_toys": 0,
                        "clear_toys": 0,
                        "possible_toys": 0,
                        "confirmed_toys": 0,
                        "active_suppliers": 0,
                    }

                trends[row["assessment_date"]]["active_suppliers"] = (
                    row["active_suppliers"] or 0
                )

            historical_trends = [
                trends[assessment_date]
                for assessment_date in sorted(trends)
            ]

            return {
                "supplier_risk": supplier_risk,
                "toy_risk": toy_risk,
                "historical_trends": historical_trends,
            }

    finally:
        engine.dispose()
