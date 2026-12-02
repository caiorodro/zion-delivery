import time
import threading
import traceback
from CardapioWeb.handleCardapioWeb import handleCardapioWeb
from CardapioWeb.log.logger import getLogger

log = getLogger('service')

class roboThread(threading.Thread):

    def __init__(self,  *args, **kwargs):
        super(roboThread, self).__init__(*args, **kwargs)

        self._waitTimeSeconds = 1
        self._On = threading.Event()
        self.Ok = False

        self.toExit = False

        try:
            self._robo = handleCardapioWeb()

            self.__running = False
            self.Ok = True

        except Exception as ex:

            log.error('Verifique se há conexão de internet e se o backend :2002 está no ar')
            log.error(f'{ex}\n{traceback.format_exc()}')

    def run(self):
        try:
            self._robo.message('Integração Zion / Cardápio Web em funcionamento! Pressione Ctrl+C para fechar...')

            while not self._On.wait(self._waitTimeSeconds):

                if not self.__running:

                    self.__running = True

                    # keepEventsCardapioWeb() faz o bootstrap sozinho no 1º
                    # ciclo (carrega empresas/credenciais se ainda não tiver).
                    self._robo.keepEventsCardapioWeb()

                    self.__running = False

        except KeyboardInterrupt:
            self._robo.message('\nTá na mão! Valeu')
            self.stop()

            self.toExit = True

    def stop(self):
        try:
            del self._robo
            self._On.set()
        except:
            pass

    def stopped(self):
        return self._On.is_set()

_thread = None

while True:
    if isinstance(_thread, roboThread):
        if _thread.toExit:
            break

    try:
        _thread = roboThread()

        if _thread.Ok:
            _thread.run()

    except Exception as ex:
        log.error(f'{ex}\n{traceback.format_exc()}')

        try:
            if _thread is not None:
                _thread.stop()
        except:
            pass

        time.sleep(30)
