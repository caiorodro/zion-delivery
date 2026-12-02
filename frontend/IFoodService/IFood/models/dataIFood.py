from dataclasses import dataclass

from IFood.models.empresaIFood import empresaIFood
from IFood.models.prefs import prefs


@dataclass
class dataIFood:
    empresa: empresaIFood
    pref: prefs
