from sqlalchemy import (
    Column,
    Date,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
)

metadata = MetaData()

dim_supplier = Table(
    "dim_supplier",
    metadata,
    Column("supplier_id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("hq_country", String),
)

dim_factory = Table(
    "dim_factory",
    metadata,
    Column("factory_id", String, primary_key=True),
    Column("supplier_id", ForeignKey("dim_supplier.supplier_id")),
    Column("name", String, nullable=False),
    Column("address_line", String),
    Column("city", String),
    Column("country", String),
)

dim_toy = Table(
    "dim_toy",
    metadata,
    Column("toy_id", String, primary_key=True),
    Column("name", String, nullable=False),
)

# fact_factory_assessment = Table(
#     "fact_factory_assessment",
#     metadata,
#     Column("factory_id", ForeignKey("dim_factory.factory_id"), primary_key=True),
#     Column("assessment_date", Date, primary_key=True),
#     Column("prevalence_per_1000", Float),
#     Column("last_refreshed", Date),
#     Column("inspection_result", String),
# )

fact_factory_labour = Table(
    "fact_factory_labour",
    metadata,
    Column("factory_id", ForeignKey("dim_factory.factory_id"), primary_key=True),
    Column("last_refreshed", Date, primary_key=True),
    Column("prevalence_per_1000", Float),
    Column("data_source", String),
)

fact_inspection = Table(
    "fact_inspection",
    metadata,
    Column("inspection_id", String, primary_key=True),
    Column("factory_id", ForeignKey("dim_factory.factory_id")),
    Column("inspection_date", Date),
    Column("inspector_id", String),
    Column("result", String),
    Column("notes", String),
)

fact_supplier_risk = Table(
    "fact_supplier_risk",
    metadata,
    Column("supplier_id", ForeignKey("dim_supplier.supplier_id"), primary_key=True),
    Column("assessment_date", Date, primary_key=True),
    Column("factory_count", Integer),
    Column("active_flag", Integer),
)

fact_toy_risk = Table(
    "fact_toy_risk",
    metadata,
    Column("finisher_id", String, primary_key=True),
    Column("toy_id", ForeignKey("dim_toy.toy_id"), primary_key=True),
    Column("assessment_date", Date, primary_key=True),
    Column("risk_status", String, nullable=False),
    Column("affected_part_count", Integer),
)