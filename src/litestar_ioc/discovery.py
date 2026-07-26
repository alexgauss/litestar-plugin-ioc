import inspect
import types
from collections.abc import Iterable
from typing import Any, get_args, get_origin, get_type_hints

from .definitions import ComponentDefinition, DependencyDefinition
from .exceptions import (
    CircularDependencyError,
    InvalidLifetimeDependencyError,
    MissingTypeAnnotationError,
    UnsupportedDependencyError,
)
from .lifetime import Lifetime, lifetime_for

_PRIMITIVES = {str, int, float, bool, bytes}


def _display(component_type: type[object]) -> str:
    return getattr(component_type, "__qualname__", repr(component_type))


def _is_supported_component(value: Any) -> bool:
    return isinstance(value, type)


def _annotation_type(annotation: Any) -> type[object] | None:
    origin = get_origin(annotation)
    if origin in (types.UnionType,):
        args = [arg for arg in get_args(annotation) if arg is not type(None)]
        return args[0] if len(args) == 1 and _is_supported_component(args[0]) else None
    if origin is not None:
        return None
    return annotation if _is_supported_component(annotation) else None


class GraphCompiler:
    def __init__(self) -> None:
        self.definitions: dict[type[object], ComponentDefinition] = {}

    def compile(self, roots: Iterable[type[object]]) -> dict[type[object], ComponentDefinition]:
        for root in roots:
            self._visit(root, [])
        self._validate_lifetimes()
        return dict(self.definitions)

    def _visit(self, component_type: type[object], path: list[type[object]]) -> None:
        if component_type in path:
            cycle = path[path.index(component_type) :] + [component_type]
            raise CircularDependencyError(
                "Circular dependency detected:\n\n" + "\n→ ".join(_display(item) for item in cycle)
            )
        if component_type in self.definitions:
            return
        if not _is_supported_component(component_type):
            raise UnsupportedDependencyError(f"Cannot construct dependency {component_type!r}.")
        if inspect.isabstract(component_type) or getattr(component_type, "_is_protocol", False):
            raise UnsupportedDependencyError(f"Cannot construct abstract or protocol type {_display(component_type)}.")

        constructor = component_type.__init__
        try:
            hints = get_type_hints(constructor)
        except Exception as exc:
            raise UnsupportedDependencyError(
                f"Could not resolve type annotations for {_display(component_type)}.__init__: {exc}"
            ) from exc

        dependencies: list[DependencyDefinition] = []
        try:
            parameters = inspect.signature(constructor).parameters.values()
        except (TypeError, ValueError) as exc:
            raise UnsupportedDependencyError(f"Cannot inspect {_display(component_type)}.__init__.") from exc

        for parameter in parameters:
            if parameter.name == "self" or parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue
            annotation = hints.get(parameter.name, parameter.annotation)
            has_default = parameter.default is not inspect.Parameter.empty
            default = parameter.default if has_default else None
            if annotation is inspect.Parameter.empty:
                if has_default:
                    dependencies.append(DependencyDefinition(parameter.name, None, True, default))
                    continue
                raise MissingTypeAnnotationError(
                    f'Cannot discover dependency graph for {_display(component_type)}.\n\n'
                    f'Constructor parameter "{parameter.name}" has no type annotation.'
                )
            dependency_type = _annotation_type(annotation)
            if dependency_type is None:
                if has_default:
                    dependencies.append(DependencyDefinition(parameter.name, None, True, default))
                    continue
                raise UnsupportedDependencyError(
                    f'Unsupported dependency annotation for {_display(component_type)}.'
                    f' Constructor parameter "{parameter.name}" is {annotation!r}.'
                )
            if dependency_type in _PRIMITIVES:
                if has_default:
                    dependencies.append(DependencyDefinition(parameter.name, None, True, default))
                    continue
                raise UnsupportedDependencyError(
                    f'Cannot inject primitive dependency "{parameter.name}" of {_display(component_type)} '
                    "without a default value."
                )
            dependencies.append(DependencyDefinition(parameter.name, dependency_type, has_default, default))
            self._visit(dependency_type, [*path, component_type])

        self.definitions[component_type] = ComponentDefinition(
            component_type, lifetime_for(component_type), tuple(dependencies)
        )

    def _validate_lifetimes(self) -> None:
        for component_type, definition in self.definitions.items():
            if definition.lifetime is not Lifetime.SINGLETON:
                continue
            self._validate_singleton_path(component_type, component_type, set())

    def _validate_singleton_path(
        self, root: type[object], current: type[object], seen: set[type[object]]
    ) -> None:
        if current in seen:
            return
        seen.add(current)
        definition = self.definitions[current]
        for dependency in definition.dependencies:
            if dependency.component_type is None:
                continue
            dependency_definition = self.definitions[dependency.component_type]
            if dependency_definition.lifetime is Lifetime.REQUEST:
                raise InvalidLifetimeDependencyError(
                    "Invalid component lifetime dependency:\n\n"
                    f"{_display(root)} [singleton]\n→ { _display(dependency.component_type)} [request]\n\n"
                    "A singleton component cannot depend on a request-scoped component."
                )
            self._validate_singleton_path(root, dependency.component_type, seen)
