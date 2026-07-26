from collections.abc import Iterable
from contextlib import AsyncExitStack, ExitStack
from typing import TypeVar

from .definitions import ComponentDefinition
from .discovery import GraphCompiler
from .exceptions import ComponentConstructionError, ComponentNotRegisteredError
from .lifetime import Lifetime
from .scope import Scope

T = TypeVar("T")


class Container:
    def __init__(self, roots: Iterable[type[object]] = ()) -> None:
        self.definitions: dict[type[object], ComponentDefinition] = GraphCompiler().compile(roots)
        self.singleton_instances: dict[type[object], object] = {}
        self._started = False
        self._exit_stack = ExitStack()
        self._async_exit_stack = AsyncExitStack()

    def create_scope(self) -> Scope:
        return Scope(self)

    def resolve(self, component_type: type[T]) -> T:
        return self._resolve(component_type, None)

    def _resolve(self, component_type: type[T], scope: Scope | None) -> T:
        definition = self.definitions.get(component_type)
        if definition is None:
            raise ComponentNotRegisteredError(f"Component {component_type!r} is not registered.")
        if definition.lifetime is Lifetime.SINGLETON:
            if component_type not in self.singleton_instances:
                self.singleton_instances[component_type] = self._construct(definition, scope)
            return self.singleton_instances[component_type]  # type: ignore[return-value]
        if definition.lifetime is Lifetime.REQUEST and scope is not None:
            if component_type not in scope.request_instances:
                scope.request_instances[component_type] = self._construct(definition, scope)
            return scope.request_instances[component_type]  # type: ignore[return-value]
        return self._construct(definition, scope)

    async def _resolve_async(self, component_type: type[T], scope: Scope) -> T:
        definition = self.definitions.get(component_type)
        if definition is None:
            raise ComponentNotRegisteredError(f"Component {component_type!r} is not registered.")
        if definition.lifetime is Lifetime.SINGLETON:
            if component_type not in self.singleton_instances:
                instance = self._construct(definition, scope)
                await self._enter(instance, self._exit_stack, self._async_exit_stack)
                self.singleton_instances[component_type] = instance
            return self.singleton_instances[component_type]  # type: ignore[return-value]
        if definition.lifetime is Lifetime.REQUEST:
            if component_type not in scope.request_instances:
                instance = self._construct(definition, scope)
                await self._enter(instance, scope._exit_stack, scope._async_exit_stack)
                scope.request_instances[component_type] = instance
            return scope.request_instances[component_type]  # type: ignore[return-value]
        return self._construct(definition, scope)  # type: ignore[return-value]

    def _construct(self, definition: ComponentDefinition, scope: Scope | None) -> object:
        arguments: dict[str, object] = {}
        for dependency in definition.dependencies:
            if dependency.component_type is None:
                arguments[dependency.parameter_name] = dependency.default_value
            elif scope is None:
                arguments[dependency.parameter_name] = self._resolve(dependency.component_type, None)
            else:
                arguments[dependency.parameter_name] = scope.resolve(dependency.component_type)
        try:
            return definition.component_type(**arguments)
        except Exception as exc:
            raise ComponentConstructionError(
                f"Failed to construct {definition.component_type.__qualname__}."
            ) from exc

    async def start(self) -> None:
        if self._started:
            return
        for component_type, definition in self.definitions.items():
            if definition.lifetime is Lifetime.SINGLETON:
                instance = self._construct(definition, None)
                await self._enter(instance, self._exit_stack, self._async_exit_stack)
                self.singleton_instances[component_type] = instance
        self._started = True

    async def close(self) -> None:
        await self._async_exit_stack.aclose()
        self._exit_stack.close()
        self.singleton_instances.clear()
        self._started = False

    async def _enter(self, instance: object, sync_stack: ExitStack, async_stack: AsyncExitStack) -> None:
        if hasattr(instance, "__aenter__") and hasattr(instance, "__aexit__"):
            await async_stack.enter_async_context(instance)  # type: ignore[arg-type]
        elif hasattr(instance, "__enter__") and hasattr(instance, "__exit__"):
            sync_stack.enter_context(instance)  # type: ignore[arg-type]

    def validate(self) -> None:
        return None
