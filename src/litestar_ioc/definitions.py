from dataclasses import dataclass
from typing import Any

from .lifetime import Lifetime


@dataclass(frozen=True, slots=True)
class DependencyDefinition:
    parameter_name: str
    component_type: type[object] | None
    has_default: bool
    default_value: Any


@dataclass(frozen=True, slots=True)
class ComponentDefinition:
    component_type: type[object]
    lifetime: Lifetime
    dependencies: tuple[DependencyDefinition, ...]
