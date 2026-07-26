import pytest

from litestar_ioc import Container, RequestScoped, Singleton


@pytest.mark.asyncio
async def test_singleton_lifecycle_is_eager_and_closes_in_reverse_order() -> None:
    events: list[str] = []

    class First(Singleton):
        async def __aenter__(self):
            events.append("first-enter")
            return self

        async def __aexit__(self, *_):
            events.append("first-exit")

    class Second(Singleton):
        def __init__(self, first: First) -> None:
            self.first = first

        async def __aenter__(self):
            events.append("second-enter")
            return self

        async def __aexit__(self, *_):
            events.append("second-exit")

    container = Container([Second])
    assert events == []
    await container.start()
    assert events == ["first-enter", "second-enter"]
    await container.close()
    assert events == ["first-enter", "second-enter", "second-exit", "first-exit"]


@pytest.mark.asyncio
async def test_request_scope_enters_and_closes_async_resources() -> None:
    events: list[str] = []

    class UnitOfWork(RequestScoped):
        async def __aenter__(self):
            events.append("enter")
            return self

        async def __aexit__(self, *_):
            events.append("exit")

    container = Container([UnitOfWork])
    scope = container.create_scope()
    await scope.resolve_async(UnitOfWork)
    await scope.resolve_async(UnitOfWork)
    assert events == ["enter"]
    await scope.close()
    assert events == ["enter", "exit"]
