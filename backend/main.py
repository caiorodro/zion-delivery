from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware

import json
import uvicorn

#from multiprocessing import cpu_count, freeze_support

from routes.routePedido import router
from routes.routeKeeta import router as routerKeeta

from cfg.config import DevelopmentConfig as config

# Chaves novas do cfg/prefs.json com seu valor default. Na subida do serviço,
# as que não existirem no arquivo são acrescentadas, pra que instalações
# antigas passem a ter a propriedade sem precisar editar o json na mão.
PREFS_DEFAULTS = {
    'ITEM_ZE_INATIVO': False,
    'IMPRIMIR_PEDIDO_INTEGRADO_KEETA': True,
    'NUMERO_VIAS_IMPRESSAO_KEETA': 1,
}

def applyPrefsDefaults(filePrefs: str = 'cfg/prefs.json'):
    try:
        with open(filePrefs, 'r', encoding='utf-8') as fi:
            data = json.loads(fi.read())

        faltantes = {k: v for k, v in PREFS_DEFAULTS.items() if k not in data}

        if not faltantes:
            return

        data.update(faltantes)

        with open(filePrefs, 'w', encoding='utf-8') as fo:
            fo.write(json.dumps(data))
    except Exception as e:
        print(f'applyPrefsDefaults: {e}')

applyPrefsDefaults()

app = FastAPI(
    title='Zion Delivery Service',
    description="Micro-serviço de back-end para integração com deliveries",
    version="1.3.3",
    terms_of_service="",
    contact={
        "name": "Zion Delivery",
        "url": "https://github.com/caiorodro/zion-delivery"
    },
    license_info={
        "name": "Zion Delivery",
        "url": "https://github.com/caiorodro/zion-delivery"
    }
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.include_router(router)
app.include_router(routerKeeta)

if __name__ == "__main__":
    #freeze_support()

    #_workers = int(cpu_count() * 0.75)

    uvicorn.run(
        "main:app", 
        host=config.URL_SERVER, 
        port=config.PORT_SERVER
        )
