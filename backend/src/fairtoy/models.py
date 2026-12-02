from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, TypeDecorator, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class UTCDateTime(TypeDecorator):
    """SQLite has no time zone type: store naive UTC, hand back aware UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value is not None else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


def utcnow() -> datetime:
    return datetime.now(UTC)


class Finisher(Base):
    __tablename__ = "finisher"
    finisher_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str]
    hq_country: Mapped[str]


class Supplier(Base):
    __tablename__ = "supplier"
    supplier_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str]
    hq_country: Mapped[str]


class Factory(Base):
    __tablename__ = "factory"
    factory_id: Mapped[str] = mapped_column(String, primary_key=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("supplier.supplier_id", deferrable=True, initially="IMMEDIATE"), index=True)
    name: Mapped[str]
    address_line: Mapped[str | None]
    city: Mapped[str | None]
    country: Mapped[str]


class Part(Base):
    __tablename__ = "part"
    part_id: Mapped[str] = mapped_column(String, primary_key=True)
    part_name: Mapped[str]


class PartSource(Base):
    __tablename__ = "part_source"
    __table_args__ = (UniqueConstraint("part_id", "factory_id"), CheckConstraint("unit_cost_cents >= 0"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    part_id: Mapped[str] = mapped_column(ForeignKey("part.part_id", deferrable=True, initially="IMMEDIATE"))
    factory_id: Mapped[str] = mapped_column(ForeignKey("factory.factory_id", deferrable=True, initially="IMMEDIATE"), index=True)
    unit_cost_cents: Mapped[int]


class Toy(Base):
    """A toy design; it owns the BOM."""

    __tablename__ = "toy"
    toy_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str]


class FinisherToy(Base):
    """A finisher's offering of a design (toys.csv row)."""

    __tablename__ = "finisher_toy"
    __table_args__ = (CheckConstraint("retail_price_cents > 0"), CheckConstraint("units_per_year >= 0"))
    finisher_id: Mapped[str] = mapped_column(ForeignKey("finisher.finisher_id", deferrable=True, initially="IMMEDIATE"), primary_key=True)
    toy_id: Mapped[str] = mapped_column(ForeignKey("toy.toy_id", deferrable=True, initially="IMMEDIATE"), primary_key=True)
    retail_price_cents: Mapped[int]
    units_per_year: Mapped[int]


class BomLine(Base):
    __tablename__ = "bom_line"
    __table_args__ = (CheckConstraint("quantity > 0"),)
    toy_id: Mapped[str] = mapped_column(ForeignKey("toy.toy_id", deferrable=True, initially="IMMEDIATE"), primary_key=True)
    part_id: Mapped[str] = mapped_column(ForeignKey("part.part_id", deferrable=True, initially="IMMEDIATE"), primary_key=True)
    quantity: Mapped[int]


def _fk(target: str) -> ForeignKey:
    return ForeignKey(target, deferrable=True, initially="IMMEDIATE")


class SupplierFlag(Base):
    """A child-labour allegation against a supplier, and its review. Rows are never deleted: they are the audit trail.

    reported -> verified (by a different finisher) -> cleared (requested by one finisher, confirmed by another).
    An unverified report can be retracted only by the finisher who made it.
    """

    __tablename__ = "supplier_flag"
    __table_args__ = (
        CheckConstraint("status IN ('reported', 'verified', 'cleared')", name="ck_flag_status"),
        CheckConstraint("(status = 'cleared') = (cleared_at IS NOT NULL)", name="ck_flag_cleared"),
        CheckConstraint("(verified_at IS NULL) = (verified_by_finisher_id IS NULL)", name="ck_flag_verified"),
        CheckConstraint("(clear_requested_at IS NULL) = (clear_requested_by_finisher_id IS NULL)", name="ck_flag_clear_request"),
        # One open flag per supplier. Partial index, spelled for both dialects.
        Index(
            "ux_flag_active", "supplier_id", unique=True,
            sqlite_where=text("status IN ('reported', 'verified')"),
            postgresql_where=text("status IN ('reported', 'verified')"),
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier_id: Mapped[str] = mapped_column(_fk("supplier.supplier_id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="reported")
    reason: Mapped[str]
    flagged_by_finisher_id: Mapped[str | None] = mapped_column(_fk("finisher.finisher_id"))
    flagged_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    related_to_supplier_id: Mapped[str | None]  # set when flagged together with a sister company
    verified_by_finisher_id: Mapped[str | None] = mapped_column(_fk("finisher.finisher_id"))
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    verification_note: Mapped[str | None]
    clear_requested_by_finisher_id: Mapped[str | None] = mapped_column(_fk("finisher.finisher_id"))
    clear_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    clear_request_note: Mapped[str | None]
    cleared_by_finisher_id: Mapped[str | None] = mapped_column(_fk("finisher.finisher_id"))
    cleared_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    clear_note: Mapped[str | None]


class FlagFactory(Base):
    """The flagged supplier's factories at the moment of the report. They stay flagged if they change owner later.

    No FK to factory: a reseed may drop a factory, and the record of what was flagged must survive that.
    """

    __tablename__ = "flag_factory"
    flag_id: Mapped[int] = mapped_column(ForeignKey("supplier_flag.id"), primary_key=True)
    factory_id: Mapped[str] = mapped_column(String, primary_key=True)


class Meta(Base):
    """schema_version (for migrations) and catalogue_version (bumped by every seed, so the API reloads)."""

    __tablename__ = "meta"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str]


SCHEMA_VERSION = "2"
CATALOGUE = [BomLine, FinisherToy, Toy, PartSource, Part, Factory, Supplier, Finisher]  # delete order
