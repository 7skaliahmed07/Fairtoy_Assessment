class RepositoryError(Exception):
    """A data-source outcome the service has to decide about (as opposed to a bug, which propagates as is)."""


class OpenFlagExists(RepositoryError):
    def __init__(self, supplier_ids: list[str]):
        super().__init__(f"open flag already exists for {', '.join(supplier_ids)}")
        self.supplier_ids = supplier_ids


class FlagChanged(RepositoryError):
    """A conditional update found the flag no longer in the expected state (someone else acted first)."""


class OrphanedFlags(RepositoryError):
    """A catalogue replacement would remove a supplier that still has flags."""
