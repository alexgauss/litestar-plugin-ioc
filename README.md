# litestar-plugin-ioc

Constructor-injection IoC for Litestar. Declare graph roots in Litestar’s
normal dependency dictionaries; reachable constructor dependencies are
discovered automatically at application startup.

## Minimal example

```python
from litestar import Controller, Litestar, get

from litestar_ioc import IoCPlugin, autowired


class UserRepository:
    async def find_all(self) -> list[dict[str, str]]:
        return [{"name": "Ada"}]


class UserService:
    def __init__(self, repository: UserRepository) -> None:
        self.repository = repository


class UserController(Controller):
    path = "/users"
    dependencies = {"service": autowired(UserService)}

    @get("/")
    async def index(self, service: UserService) -> list[dict[str, str]]:
        return await service.repository.find_all()


app = Litestar([UserController], plugins=[IoCPlugin()])
```

Only `UserService` is an explicit root. `UserRepository` is registered because
it appears in the service constructor. No service list is passed to the plugin.

## Lifetimes

Plain classes are transient. Use markers when a component should be reused:

```python
from litestar_ioc import RequestScoped, Singleton


class DatabasePool(Singleton):
    pass  # one instance per Litestar application


class UnitOfWork(RequestScoped):
    pass  # one instance per request
```

Singletons are application-local, never process-global. A second Litestar
application receives a separate pool instance.

## Lifecycle-managed resources

Components may implement synchronous or asynchronous context-manager protocols.
Singleton resources are entered during application startup and closed during
shutdown. Request-scoped resources are entered on first resolution and closed
when the request ends.

```python
class DatabasePool(Singleton):
    async def __aenter__(self) -> "DatabasePool":
        self.connection = await open_connection()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.connection.close()
```

## Constructor rules

- Required dependencies need concrete type annotations.
- Forward references are resolved during startup.
- `*args` and `**kwargs` are ignored.
- Primitive values such as `str`, `int`, and `float` are not injected.
- A primitive constructor argument with a default uses that default.
- Cycles, unresolved annotations, abstract types, and captive request-scoped
  dependencies fail during application initialization.

## Supported versions

This release targets Python 3.14+ and Litestar 2.24.x. Reflection and graph
validation happen once during application initialization; request resolution
uses precompiled component metadata and the active request scope.

## Development

```text
python -m pip install -e '.[dev]'
pytest
ruff check .
mypy src
```
