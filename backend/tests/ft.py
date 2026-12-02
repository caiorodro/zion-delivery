
import json

with open('C:/Projetos/Zion_Delivery_Nativo_V2/backend/cfg/prefs.json', 'r', encoding='utf-8') as fi:
    data = json.loads(fi.read())

    r = data.get('FATURAMENTO_AUTOMATICO', False)

    print(r)