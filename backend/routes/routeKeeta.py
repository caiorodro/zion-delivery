import json

from fastapi import APIRouter, BackgroundTasks, Request, Response

from Keeta.views.integracao import integracao as integracaoKeeta

from log.logger import Logger

router = APIRouter()

# A Keeta assina o newEvent com HMAC-SHA256 do corpo (client secret,
# base64). Enquanto não confirmarmos com pedido real que o cálculo bate,
# assinatura inválida só vai pro log e o evento é processado mesmo assim.
# Depois de validado, trocar pra True: aí assinatura inválida = 403.
RECUSAR_ASSINATURA_INVALIDA = False


def _processaEvento(evento: dict, merchantId: str):
    try:
        integracaoKeeta().processaEventoWebhook(evento, merchantId)
    except Exception as ex:
        Logger(
            f"webhookKeeta error ({evento.get('eventType')} pedido Keeta {evento.get('orderId')})",
            ex
        ).write()


@router.post('/v1/newEvent', status_code=204)
@router.post('/api/open/opendelivery/v1/newEvent', status_code=204, include_in_schema=False)
async def newEventKeeta(request: Request, background: BackgroundTasks):
    # Webhook da Keeta (ordersWebhookURL cadastrado no merchantOnboarding).
    # Responde 204 na hora e processa em background (busca o pedido,
    # grava e confirma) -- a Keeta não espera a gravação.
    body = await request.body()

    merchantId = request.headers.get('X-App-MerchantId', '')
    signature = request.headers.get('X-App-Signature', '')

    try:
        evento = json.loads(body.decode('utf-8'))
    except Exception as ex:
        Logger('webhookKeeta: corpo inválido', ex).write()
        return Response(status_code=400)

    if not isinstance(evento, dict):
        return Response(status_code=400)

    keeta = integracaoKeeta()
    keeta.carregaCredenciais(merchantId)

    if not keeta.validaAssinaturaWebhook(body, signature):
        Logger(
            f"webhookKeeta: assinatura inválida (pedido Keeta {evento.get('orderId')}, "
            f"merchant {merchantId}, X-App-Id {request.headers.get('X-App-Id', '')}, "
            f"X-App-Signature {signature})"
        ).write()

        if RECUSAR_ASSINATURA_INVALIDA:
            return Response(status_code=403)

    background.add_task(_processaEvento, evento, merchantId)

    return Response(status_code=204)
