from dataclasses import dataclass


@dataclass
class prefs:
    # Defaults para o robô não morrer se cfg/prefs.json ganhar ou perder
    # uma chave (mesmo padrão do IFoodService/KeetaService).
    ACEITE_AUTOMATICO_ZE: bool = True
