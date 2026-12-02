from dataclasses import dataclass

@dataclass
class class1:
    A: str
    B: str

lista = [
    class1(A='A', B='B'),
    class1(A='C', B='D'),
    class1(A='E', B='F'),
    class1(A='G', B='H')
]

dados = [item.__dict__ for item in lista]
print(dados)

