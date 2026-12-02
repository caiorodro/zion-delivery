import win32print

from models.prefs import prefs


class gavetaDeCaixa:
    def __init__(self):
        self.printerName = win32print.GetDefaultPrinter()

        self.escpos_command = b'\x1B\x70\x00\x19\xFA'

    def abreGaveta(self):
        printer_handle = win32print.OpenPrinter(self.printerName)

        try:
            win32print.StartDocPrinter(printer_handle, 1, ("ESC/POS Print Job", None, "RAW"))
            win32print.StartPagePrinter(printer_handle)
            
            win32print.WritePrinter(printer_handle, self.escpos_command)
            
            win32print.EndPagePrinter(printer_handle)
            win32print.EndDocPrinter(printer_handle)
        finally:
            win32print.ClosePrinter(printer_handle)
