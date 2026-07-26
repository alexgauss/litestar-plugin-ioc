from typing import Any, TypeVar, cast

from litestar import Litestar, Request
from litestar.config.app import AppConfig
from litestar.middleware import DefineMiddleware
from litestar.plugins import InitPlugin

from .autowired import AutowiredProvide
from .container import Container
from .exceptions import ContainerNotAvailableError

T = TypeVar("T")
_CONTAINER_KEY = "__litestar_ioc_container__"
_SCOPE_KEY = "__litestar_ioc_scope__"


async def resolve_from_request[T](request: object, component_type: type[T]) -> T:
    if not isinstance(request, Request):
        raise ContainerNotAvailableError("Autowired dependencies require a Litestar Request.")
    scope = request.scope.get(_SCOPE_KEY)
    if scope is None:
        container = request.app.state.get(_CONTAINER_KEY)
        if container is None:
            raise ContainerNotAvailableError("No IoC container is attached to the Litestar application.")
        return cast(T, container.resolve(component_type))
    return cast(T, await cast(Any, scope).resolve_async(component_type))


class IoCScopeMiddleware:
    def __init__(self, app: Any, **_: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        container = Litestar.from_scope(cast(Any, scope)).state.get(_CONTAINER_KEY)
        if container is None:
            await self.app(scope, receive, send)
            return
        request_scope = container.create_scope()
        scope[_SCOPE_KEY] = request_scope
        try:
            await self.app(scope, receive, send)
        finally:
            await request_scope.close()


def _iter_dependencies(value: Any) -> list[AutowiredProvide]:
    dependencies = getattr(value, "dependencies", None)
    if not dependencies:
        return []
    return [item for item in dependencies.values() if isinstance(item, AutowiredProvide)]


def _collect_roots(route_handlers: list[Any], app_dependencies: dict[str, Any]) -> set[type[object]]:
    roots: set[type[object]] = {
        item.component_type for item in app_dependencies.values() if isinstance(item, AutowiredProvide)
    }
    pending = list(route_handlers)
    seen: set[int] = set()
    while pending:
        handler = pending.pop()
        if id(handler) in seen:
            continue
        seen.add(id(handler))
        roots.update(item.component_type for item in _iter_dependencies(handler))
        children = getattr(handler, "route_handlers", None) or getattr(handler, "children", None) or ()
        pending.extend(children)
    return roots


class IoCPlugin(InitPlugin):
    def on_app_init(self, app_config: AppConfig) -> AppConfig:
        roots = _collect_roots(list(app_config.route_handlers), app_config.dependencies)
        container = Container(roots)
        app_config.state[_CONTAINER_KEY] = container
        app_config.middleware.append(DefineMiddleware(IoCScopeMiddleware))  # type: ignore[arg-type]

        async def startup() -> None:
            await container.start()

        async def shutdown() -> None:
            await container.close()

        app_config.on_startup.append(startup)
        app_config.on_shutdown.append(shutdown)
        return app_config
