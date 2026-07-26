from typing import TypeVar

from litestar.di import Provide
from litestar import Request

T = TypeVar("T")


class AutowiredProvide(Provide):
    def __init__(self, component_type: type[T]) -> None:
        self.component_type = component_type
        super().__init__(self._provide, use_cache=False)

    async def _provide(self, request: Request) -> T:
        from .plugin import resolve_from_request

        return await resolve_from_request(request, self.component_type)


def autowired(component_type: type[T]) -> AutowiredProvide:
    return AutowiredProvide(component_type)
