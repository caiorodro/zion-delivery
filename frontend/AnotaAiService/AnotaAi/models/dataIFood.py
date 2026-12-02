from pydantic import BaseModel

from IFood.models.empresaIFood import empresaIFood
from IFood.models.prefs import prefs

class dataIFood(BaseModel):
    empresa: empresaIFood
    pref: prefs
