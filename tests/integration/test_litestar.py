from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import ClassVar

import httpx
import pytest
from litestar import Controller, Litestar, get

from litestar_ioc import IoCPlugin, RequestScoped, Singleton, autowired


@asynccontextmanager
async def client_for(app: Litestar) -> AsyncIterator[httpx.AsyncClient]:
    lifespan = app.lifespan()
    await lifespan.__aenter__()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        await lifespan.__aexit__(None, None, None)


@pytest.mark.asyncio
async def test_controller_injection_and_application_singleton() -> None:
    class Pool(Singleton):
        pass

    class Repository:
        def __init__(self, pool: Pool) -> None:
            self.pool = pool

    class Service:
        def __init__(self, repository: Repository) -> None:
            self.repository = repository

    class TestController(Controller):
        path = "/users"
        dependencies: ClassVar = {"service": autowired(Service)}

        @get("/")
        async def index(self, service: Service) -> dict[str, int]:
            return {"service": id(service), "pool": id(service.repository.pool)}

    app = Litestar([TestController], plugins=[IoCPlugin()])
    async with client_for(app) as client:
        first = (await client.get("/users/")).json()
        second = (await client.get("/users/")).json()
    assert first["pool"] == second["pool"]
    assert first["service"] != second["service"]


@pytest.mark.asyncio
async def test_request_scoped_component_is_reused_per_request() -> None:
    class UnitOfWork(RequestScoped):
        pass

    class TestController(Controller):
        path = "/scope"
        dependencies: ClassVar = {"unit": autowired(UnitOfWork)}

        @get("/")
        async def index(self, unit: UnitOfWork) -> dict[str, int]:
            return {"unit": id(unit)}

    app = Litestar([TestController], plugins=[IoCPlugin()])
    async with client_for(app) as client:
        first = (await client.get("/scope/")).json()["unit"]
        second = (await client.get("/scope/")).json()["unit"]
    assert first != second


@pytest.mark.asyncio
async def test_multiple_applications_have_isolated_containers() -> None:
    class Pool(Singleton):
        pass

    class TestController(Controller):
        dependencies: ClassVar = {"pool": autowired(Pool)}

        @get("/")
        async def index(self, pool: Pool) -> dict[str, int]:
            return {"pool": id(pool)}

    app_a = Litestar([TestController], plugins=[IoCPlugin()])
    app_b = Litestar([TestController], plugins=[IoCPlugin()])
    assert app_a.state.get("__litestar_ioc_container__") is not app_b.state.get(
        "__litestar_ioc_container__"
    )
    async with client_for(app_a) as client_a, client_for(app_b) as client_b:
        pool_a = (await client_a.get("/")).json()["pool"]
        pool_b = (await client_b.get("/")).json()["pool"]
    assert pool_a != pool_b
