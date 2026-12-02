from dataclasses import fields


def from_dict(cls, data: dict):
    """Constrói um dataclass a partir de um dict ignorando chaves
    desconhecidas -- mesmo comportamento padrão do pydantic BaseModel
    (extra='ignore') que este robô dependia pra não quebrar se a API do
    iFood ou o backend ganharem/perderem um campo."""
    data = data or {}
    known = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in known})
