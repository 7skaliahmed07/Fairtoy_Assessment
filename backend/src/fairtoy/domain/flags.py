from dataclasses import dataclass, field

from .exposure import Flagged, Source
from .records import FlagRec


@dataclass(frozen=True)
class FlagState:
    """The open flags and what they cover."""

    flags: dict[str, FlagRec]  # supplier_id -> open flag (reported or verified)
    factory_flag: dict[str, str] = field(default_factory=dict)  # captured factory -> flagged supplier_id

    @classmethod
    def of(cls, open_flags: list[FlagRec]) -> "FlagState":
        factory_flag: dict[str, str] = {}
        for f in sorted(open_flags, key=lambda f: f.id):
            for fac in f.factory_ids:
                factory_flag.setdefault(fac, f.supplier_id)
        return cls({f.supplier_id: f for f in open_flags}, factory_flag)

    @property
    def flagged(self) -> Flagged:
        return Flagged(frozenset(self.flags), frozenset(self.factory_flag))

    def flag_supplier_of(self, src: Source) -> str | None:
        """Which flag a source counts against: its supplier's own flag, else the flag that captured its factory."""
        return src.supplier_id if src.supplier_id in self.flags else self.factory_flag.get(src.factory_id)
