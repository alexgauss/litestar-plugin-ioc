from __future__ import annotations

from contextlib import AsyncExitStack, ExitStack
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from .container import Container

T = TypeVar("T")


class Scope:
    def __init__(self, container: Container) -> None:
        self.container = container
        self.request_instances: dict[type[object], object] = {}
        self._exit_stack = ExitStack()
        self._async_exit_stack = AsyncExitStack()
        self._closed = False

    def resolve(self, component_type: type[T]) -> T:
        if self._closed:
            raise RuntimeError("Cannot resolve components from a closed scope.")
        return self.container._resolve(component_type, self)

    async def resolve_async(self, component_type: type[T]) -> T:
        if self._closed:
            raise RuntimeError("Cannot resolve components from a closed scope.")
        return await self.container._resolve_async(component_type, self)

    async def close(self) -> None:
        await self._async_exit_stack.aclose()
        self._exit_stack.close()
        self._closed = True
        self.request_instances.clear()
