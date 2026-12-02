import os

import qrcode


class Zion_Qr:
    """Cópia de C:\\Projetos\\robo_zeDelivery\\utils\\Zion_Qr.py -- gera o
    QR Code impresso no cupom (extraído de 'CHAVE: ...' embutido no
    comentário do pedido, ver printComanda.extraiChaveQrCode)."""

    def __init__(self):
        self.Qr = None

    def createQrCode(self, qrCodeText):
        self.Qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=5,
            border=4
        )

        self.Qr.add_data(qrCodeText)
        self.Qr.make()

        img = self.Qr.make_image()

        _file = 'qrImage.png'

        if os.path.exists(_file):
            os.remove(_file)

        img.save(_file)

        return _file
