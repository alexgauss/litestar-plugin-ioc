import pytest

from litestar_ioc import (
    CircularDependencyError,
    Container,
    InvalidLifetimeDependencyError,
    MissingTypeAnnotationError,
    RequestScoped,
    Singleton,
    UnsupportedDependencyError,
)


def test_nested_graph_and_singleton_identity() -> None:
    class Settings(Singleton):
        pass

    class Repository:
        def __init__(self, settings: Settings) -> None:
            self.settings = settings

    class Service:
        def __init__(self, repository: Repository) -> None:
            self.repository = repository

    container = Container([Service])
    first = container.resolve(Service)
    second = container.resolve(Service)
    assert first is not second
    assert first.repository.settings is second.repository.settings


def test_request_scope_caches_request_dependencies() -> None:
    class UnitOfWork(RequestScoped):
        pass

    class Service:
        def __init__(self, unit: UnitOfWork) -> None:
            self.unit = unit

    container = Container([Service])
    scope_a = container.create_scope()
    scope_b = container.create_scope()
    assert scope_a.resolve(UnitOfWork) is scope_a.resolve(UnitOfWork)
    assert scope_a.resolve(UnitOfWork) is not scope_b.resolve(UnitOfWork)
    assert scope_a.resolve(Service).unit is scope_a.resolve(UnitOfWork)


def test_missing_annotation_fails_at_compile_time() -> None:
    class Broken:
        def __init__(self, dependency) -> None:  # type: ignore[no-untyped-def]
            pass

    with pytest.raises(MissingTypeAnnotationError):
        Container([Broken])


def test_cycles_and_captive_dependencies_fail() -> None:
    class A:
        def __init__(self, b: object) -> None:
            pass

    class B:
        def __init__(self, a: A) -> None:
            pass

    A.__init__.__annotations__["b"] = B

    with pytest.raises(CircularDependencyError):
        Container([A])

    class RequestDependency(RequestScoped):
        pass

    class SingletonDependency(Singleton):
        def __init__(self, dependency: RequestDependency) -> None:
            pass

    with pytest.raises(InvalidLifetimeDependencyError):
        Container([SingletonDependency])


def test_required_primitive_is_unsupported_but_default_is_allowed() -> None:
    class Broken:
        def __init__(self, timeout: float) -> None:
            pass

    with pytest.raises(UnsupportedDependencyError):
        Container([Broken])

    class Valid:
        def __init__(self, timeout: float = 1.0) -> None:
            self.timeout = timeout

    assert Container([Valid]).resolve(Valid).timeout == 1.0
