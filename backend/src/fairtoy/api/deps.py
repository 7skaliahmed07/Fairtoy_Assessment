"""Composition root for a request: wires repositories (data source) into the service (business logic)."""

from collections.abc import Iterator

from fastapi import Request

from ..repositories import CatalogueRepository, FlagRepository
from ..services import Service


def service(request: Request) -> Iterator[Service]:
    """One session per request, shared by that request's repositories. The service never sees the session."""
    with request.app.state.sessionmaker() as db:
        catalogue = request.app.state.catalogues.get(CatalogueRepository(db))
        yield Service(catalogue, FlagRepository(db))
