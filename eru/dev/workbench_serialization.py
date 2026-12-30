"""Typed tool-value serialization used by the Eru developer workbench."""

from __future__ import annotations

import collections.abc
import inspect
from dataclasses import MISSING, asdict, fields, is_dataclass
from decimal import Decimal
from enum import Enum
from types import UnionType
from typing import Any, Union, get_args, get_origin, get_type_hints

def _type_name(annotation: Any) -> str:
    if annotation is inspect.Parameter.empty:
        return "Any"
    if annotation is Any:
        return "Any"
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return " | ".join(item.value for item in annotation)
    if is_dataclass(annotation):
        return f"{annotation.__name__} object"
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin in (Union, UnionType):
        return " | ".join(_type_name(item) for item in arguments)
    if origin is not None:
        name = getattr(origin, "__name__", str(origin))
        if arguments:
            return f"{name}[{', '.join(_type_name(item) for item in arguments)}]"
        return name
    return getattr(annotation, "__name__", str(annotation))


def _json_template(annotation: Any) -> Any:
    if annotation is Any or annotation is object or annotation is inspect.Parameter.empty:
        return None
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return next(iter(annotation)).value
    if is_dataclass(annotation):
        hints = get_type_hints(annotation)
        return {
            item.name: _json_template(hints.get(item.name, item.type))
            for item in fields(annotation)
            if item.default is MISSING and item.default_factory is MISSING
        }
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin in (Union, UnionType):
        choices = [item for item in arguments if item is not type(None)]
        return None if len(choices) != len(arguments) else _json_template(choices[0])
    if origin in (tuple, list, set, frozenset, collections.abc.Iterable):
        return []
    if origin in (dict, collections.abc.Mapping):
        return {}
    if annotation is str:
        return ""
    if annotation is bool:
        return False
    if annotation in (int, float, Decimal):
        return 0
    if isinstance(annotation, type) and issubclass(annotation, str):
        return ""
    return None


def _decode_tool_value(value: Any, annotation: Any) -> Any:
    if annotation is Any or annotation is object or annotation is inspect.Parameter.empty:
        return value
    if value is None:
        if annotation is type(None) or type(None) in get_args(annotation):
            return None
        raise TypeError(f"expected {_type_name(annotation)}, got null")
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return annotation(value)
    if is_dataclass(annotation):
        if not isinstance(value, dict):
            raise TypeError(f"expected an object for {_type_name(annotation)}")
        known_fields = {item.name for item in fields(annotation)}
        unknown = set(value) - known_fields
        if unknown:
            raise TypeError(f"unknown {_type_name(annotation)} field(s): {', '.join(sorted(unknown))}")
        hints = get_type_hints(annotation)
        return annotation(**{
            key: _decode_tool_value(item, hints.get(key, Any))
            for key, item in value.items()
        })
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin in (Union, UnionType):
        failures = []
        for choice in arguments:
            if choice is type(None):
                continue
            try:
                return _decode_tool_value(value, choice)
            except (TypeError, ValueError, KeyError) as error:
                failures.append(str(error))
        raise TypeError(f"value does not match {_type_name(annotation)}: {'; '.join(failures)}")
    if origin is tuple:
        if not isinstance(value, (tuple, list)):
            raise TypeError(f"expected an array for {_type_name(annotation)}")
        if len(arguments) == 2 and arguments[1] is Ellipsis:
            return tuple(_decode_tool_value(item, arguments[0]) for item in value)
        if arguments and len(arguments) != len(value):
            raise TypeError(f"expected {len(arguments)} values for {_type_name(annotation)}")
        return tuple(
            _decode_tool_value(item, arguments[index] if arguments else Any)
            for index, item in enumerate(value)
        )
    if origin in (list, set, frozenset, collections.abc.Iterable, collections.abc.Sequence):
        if not isinstance(value, (tuple, list)):
            raise TypeError(f"expected an array for {_type_name(annotation)}")
        item_type = arguments[0] if arguments else Any
        decoded = [_decode_tool_value(item, item_type) for item in value]
        if origin is set:
            return set(decoded)
        if origin is frozenset:
            return frozenset(decoded)
        return decoded if origin is list else tuple(decoded)
    if origin in (dict, collections.abc.Mapping):
        if not isinstance(value, dict):
            raise TypeError(f"expected an object for {_type_name(annotation)}")
        key_type, item_type = arguments or (Any, Any)
        return {
            _decode_tool_value(key, key_type): _decode_tool_value(item, item_type)
            for key, item in value.items()
        }
    if annotation is bool:
        if not isinstance(value, bool):
            raise TypeError("expected a boolean")
        return value
    if annotation is str:
        if not isinstance(value, str):
            raise TypeError("expected a string")
        return value
    if annotation is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("expected an integer")
        return value
    if annotation is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("expected a number")
        return float(value)
    if annotation is Decimal:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise TypeError("expected a decimal number")
        return Decimal(str(value))
    if isinstance(annotation, type) and issubclass(annotation, str):
        if not isinstance(value, str):
            raise TypeError(f"expected a string for {_type_name(annotation)}")
        return annotation(value)
    return value


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {key: _json_value(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


