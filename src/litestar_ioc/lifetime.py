from enum import Enum


class Lifetime(Enum):
    SINGLETON = "singleton"
    REQUEST = "request"
    TRANSIENT = "transient"


class Singleton:
    __ioc_lifetime__ = Lifetime.SINGLETON


class RequestScoped:
    __ioc_lifetime__ = Lifetime.REQUEST


def lifetime_for(component_type: type[object]) -> Lifetime:
    return getattr(component_type, "__ioc_lifetime__", Lifetime.TRANSIENT)
