"""Utilitários para reconstruir dataclasses a partir de dict/JSON cru
(ex.: payload de webhook/API de terceiros como IFood, Keeta, AnotaAi).

O Pydantic V2 fazia isso de graça: `Modelo(**dict_bruto)` convertia
recursivamente cada sub-dict/lista-de-dict no tipo aninhado declarado, e
`.json()`/`json.dumps(x, default=pydantic_encoder)` sabia serializar de
volta. `dataclasses` puro não faz nem uma coisa nem outra — `from_dict` e
`dataclass_json_default` abaixo repõem esse comportamento.
"""

import dataclasses
import typing


def _unwrap_optional(tp):
    """Se tp for Optional[X] (== Union[X, None]), devolve X; senão devolve tp
    sem alteração."""
    if typing.get_origin(tp) is typing.Union:
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        if len(args) == 1:
            return args[0]
    return tp


def from_dict(cls, data):
    """Constrói uma instância de `cls` (uma dataclass) a partir de `data`
    (dict), convertendo recursivamente campos que sejam outra dataclass ou
    `List[dataclass]`.

    - Chaves de `data` sem campo correspondente em `cls` são ignoradas
      (mesmo comportamento padrão do Pydantic: extra="ignore").
    - Campos cujo nome Python difere da chave no JSON (ex.: `from_` vindo de
      `"from"`, que é palavra reservada) podem declarar um dicionário de
      classe `_ALIASES = {"nome_python": "chave_json"}`.
    - `None` é preservado como `None` (não tenta recursar).
    """
    if data is None:
        return None

    if not dataclasses.is_dataclass(cls):
        return data

    hints = typing.get_type_hints(cls)
    aliases = getattr(cls, "_ALIASES", {})
    kwargs = {}

    for f in dataclasses.fields(cls):
        json_key = aliases.get(f.name, f.name)
        if json_key not in data:
            continue

        value = data[json_key]
        field_type = _unwrap_optional(hints.get(f.name, f.type))
        origin = typing.get_origin(field_type)

        if value is None:
            kwargs[f.name] = None
        elif dataclasses.is_dataclass(field_type) and isinstance(value, dict):
            kwargs[f.name] = from_dict(field_type, value)
        elif origin in (list, typing.List):
            item_type = typing.get_args(field_type)
            item_type = _unwrap_optional(item_type[0]) if item_type else None
            if item_type is not None and dataclasses.is_dataclass(item_type):
                kwargs[f.name] = [
                    from_dict(item_type, item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                kwargs[f.name] = value
        else:
            kwargs[f.name] = value

    return cls(**kwargs)


def dataclass_json_default(obj):
    """Callback para `json.dumps(x, default=dataclass_json_default)` —
    substitui `from pydantic.json import pydantic_encoder`. Serializa
    instâncias de dataclass (recursivamente) e `date`/`datetime` como o
    `json` padrão não sabe fazer sozinho."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.asdict(obj)

    import datetime as _datetime

    if isinstance(obj, (_datetime.date, _datetime.datetime)):
        return obj.isoformat()

    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")
