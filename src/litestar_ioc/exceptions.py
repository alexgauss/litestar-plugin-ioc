class IoCError(Exception):
    """Base exception for the IoC package."""


class ComponentDiscoveryError(IoCError):
    pass


class ComponentConstructionError(IoCError):
    pass


class MissingTypeAnnotationError(ComponentDiscoveryError):
    pass


class UnsupportedDependencyError(ComponentDiscoveryError):
    pass


class CircularDependencyError(ComponentDiscoveryError):
    pass


class InvalidLifetimeDependencyError(ComponentDiscoveryError):
    pass


class ComponentNotRegisteredError(IoCError):
    pass


class ContainerNotAvailableError(IoCError):
    pass
