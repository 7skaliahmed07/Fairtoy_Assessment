from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ..config import Settings
from ..db import make_engine, make_sessionmaker, prepare
from ..seed import is_empty, seed
from ..repositories import CatalogueRepository
from ..services import CatalogueCache
from . import errors
from .routes import router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings)
        prepare(engine)  # create the schema, or migrate an older one, keeping flags
        if is_empty(engine):  # first run on a fresh clone: no manual seed step needed
            seed(engine, settings.raw_data_dir)
        app.state.sessionmaker = make_sessionmaker(engine)
        with app.state.sessionmaker() as db:
            app.state.catalogues = CatalogueCache(CatalogueRepository(db).load())  # reloads when a seed bumps catalogue_version
        yield
        engine.dispose()

    app = FastAPI(title="FairToy API", lifespan=lifespan, generate_unique_id_function=lambda r: r.name)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST"], allow_headers=["*"])
    errors.install(app)
    app.include_router(router)
    return app
