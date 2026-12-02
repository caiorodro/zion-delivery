from datetime import datetime, time
from typing import List
import inspect
import psutil
import os
import subprocess

import flet as ft

from models.comboProduto import comboProduto

class utils:

    @staticmethod
    def instalaLimpezaDeDialogos(page: ft.Page):
        """Vazamento de memória/lentidão gradativa: no Flet 0.26,
        page.open(dlg) faz page.overlay.append(dlg), mas page.close(dlg)
        só seta open=False -- NUNCA tira o diálogo do overlay. Como quase
        todo aviso/confirmação da tela cria um diálogo novo (zBanner,
        zAlert, confirmações de cancelar/finalizar, janela de transporte,
        período...), o overlay cresce o dia inteiro: o índice de controles
        do Python e a árvore de widgets do Flutter acumulam centenas de
        diálogos fechados e cada atualização fica mais lenta.

        Aqui o page.open passa a remover do overlay os diálogos já
        fechados antes de abrir o próximo (os reaproveitados, tipo
        dlgPedidos, voltam pro overlay sozinhos no próximo open). E o
        page.close ignora diálogo que já saiu da página, em vez de
        estourar no control.update().

        Só remove diálogo fechado há mais de ESPERA_REMOCAO_SEG: tirar do
        overlay um diálogo que ACABOU de fechar (page.close(dlg) seguido de
        snack/page.open no mesmo clique) corta a animação de fechamento no
        Flutter e a barreira modal fica presa por cima da tela inteira --
        tela branca/escurecida que não responde mais."""
        import time

        ESPERA_REMOCAO_SEG = 2.0

        openOriginal = page.open
        closeOriginal = page.close

        def openComLimpeza(control: ft.Control):
            try:
                agora = time.monotonic()
                remover = []

                for c in page.overlay:
                    if c is control or getattr(c, 'open', None) is not False:
                        continue

                    # Fechado sem passar pelo page.close (open=False direto,
                    # ou dispensado clicando fora): conta a partir de agora.
                    fechadoEm = getattr(c, '_zionFechadoEm', None)

                    if fechadoEm is None:
                        c._zionFechadoEm = agora
                    elif agora - fechadoEm >= ESPERA_REMOCAO_SEG:
                        remover.append(c)

                if len(remover) > 0:
                    for c in remover:
                        page.overlay.remove(c)

                    page.update()
            except Exception as ex:
                print(f'[instalaLimpezaDeDialogos] Falha ao limpar overlay: {ex}')

            # Reaberto (dlg reaproveitado): zera a marca de fechamento.
            try:
                control._zionFechadoEm = None
            except Exception:
                pass

            openOriginal(control)

        def closeSeguro(control: ft.Control):
            try:
                control._zionFechadoEm = time.monotonic()
            except Exception:
                pass

            if getattr(control, 'page', None) is None:
                control.open = False
                return

            closeOriginal(control)

        page.open = openComLimpeza
        page.close = closeSeguro

    @staticmethod
    def fromDict(cls, data: dict):
        """Instancia cls(**data) ignorando chaves que cls não declara --
        protege contra o backend mandar um campo novo que esse frontend
        ainda não conhece (rollout por cliente: backend às vezes é
        atualizado em todos os servidores antes do frontend ser
        atualizado em cada cliente). Sem isso, dataclass(**data) estoura
        TypeError na primeira chave extra. Mesmo padrão já usado em
        infra/db.py::_instancia, do lado do backend."""
        params = set(inspect.signature(cls.__init__).parameters) - {'self'}
        filtrado = {k: v for k, v in data.items() if k in params}

        return cls(**filtrado)

    @staticmethod
    def OnlyNumbers(value: str) -> str:
        nums = []

        for i in range(10):
            nums.append(str(i))

        return ''.join(
            [item for item in value if item in nums]
        )
    
    @staticmethod
    def onlyNumbers(value: str) -> str:
        nums = []

        for i in range(10):
            nums.append(str(i))

        nums.append('.')

        return ''.join(
            [item for item in value if item in nums]
        )

    @staticmethod
    def onlyNumbers0(value: str) -> str:
        # Alias de OnlyNumbers -- mesmo nome usado em Zeus/nfceZeus.py
        # (copiado do Zion_PDV_Nativo, que tem esse método com esse nome
        # exato). Mantido separado em vez de só renomear OnlyNumbers pra
        # não quebrar quem já chama OnlyNumbers noutro lugar do V2.
        return utils.OnlyNumbers(value)

    @staticmethod
    def onlyDigits(value: str) -> str:
        nums = []

        for i in range(10):
            nums.append(str(i))

        nums.append('.')
        nums.append('-')

        return ''.join(
            [item for item in value if item in nums]
        )
    
    @staticmethod
    def toNumber(value: str) -> float:

        if isinstance(value, int):
            value = str(value)

        number = value.replace('.', '')
        number = number.replace(',', '.')

        number = utils.onlyDigits(number)

        return float(number)

    @staticmethod
    def currencyFormat(value: float) -> str:
        formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        if value < 0:
            return f"R$ ({formatted[1:]})"

        return f"R$ {formatted}"

    @staticmethod
    def getPrinters() -> List[str]:
        try:
            import win32print

            printers = win32print.EnumPrinters(
                win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            )

            return [item[2] for item in printers]
        except:
            return []

    @staticmethod
    def getDefaultPrinter() -> str:
        try:
            import win32print

            return win32print.GetDefaultPrinter()
        except:
            return ''

    @staticmethod
    def validChar(value: str) -> bool:
        notValid = [
            'tab',
            'caps lock',
            'space',
            'del',
            'backspace',
            'shift',
            'control',
            'alt',
            'f1',
            'f2',
            'f3',
            'f4',
            'f5',
            'f6',
            'f7',
            'f8',
            'f9',
            'f10',
            'f12',
            'escape',
            'enter',
            'num lock',
            'numpad decimal',
            'numpad subtract',
            'numpad divide',
            'numpad add',
            'arrow right',
            'arrow left',
            'arrow down',
            'arrow up'
        ]

        return value.lower() not in notValid

    @staticmethod
    def toFloat(value: any) -> float:
        if isinstance(value, str):
            value = float(value.replace(',', '.'))

        return float(value)
    
    @staticmethod
    def displaySaldo(value: float):
        if int(value) == value:
            return int(value)
        
        elif int(value) != value:
            return value

    @staticmethod
    async def isRunning(pName: str) -> bool:

        try:
            retorno = [process for process in psutil.process_iter(['name'])
                        if process.info['name'] == pName]

            return len(retorno) > 0

        except Exception as ex:

            d = utils.OnlyNumbers(
                datetime.strftime(
                    datetime.now(),
                    '%d/%m/%Y %H:%M:%S'
                )
            )

            _file = os.path.join(
                f'{os.getcwd()}/log',
                f'log_{d}.txt'
            )

            with open(_file, 'w') as fi:
                if isinstance(ex.args, tuple):
                    fi.write(str(ex.args[0]))

                elif isinstance(ex.args, str):
                    fi.write(ex.args)

            return False

    @staticmethod
    async def startProcess(pName: str) -> bool:
        if not os.path.exists(pName):
            raise Exception(f'O programa [{pName}] não foi encontrado')
        
        if await utils.isRunning(pName):
            raise Exception(f'O programa [{pName}] já está em execução')
        
        try:
            subprocess.Popen(pName, shell=True)

            return True
        except Exception as ex:

            d = utils.OnlyNumbers(
                datetime.strftime(
                    datetime.now(),
                    '%d/%m/%Y %H:%M:%S'
                )
            )

            _file = os.path.join(
                f'{os.getcwd()}/log',
                f'log_{d}.txt'
            )

            with open(_file, 'w') as fi:
                try:
                    fi.write(ex.args[0])
                except:
                    fi.write(ex.msg)

            return False

    @staticmethod
    async def stopProcess(pName: str) -> bool:

        if not await utils.isRunning(pName):
            return True

        try:
            while await utils.isRunning(pName):
                os.system(f'taskkill /IM {pName} /F')
                time.sleep(1)

            return True
        except Exception as ex:

            d = utils.OnlyNumbers(
                datetime.strftime(
                    datetime.now(),
                    '%d/%m/%Y %H:%M:%S'
                )
            )

            _file = os.path.join(
                f'{os.getcwd()}/log',
                f'log_{d}.txt'
            )

            with open(_file, 'w') as fi:
                try:
                    fi.write(ex.args[0])
                except:
                    fi.write(ex.msg)

            return False

    @staticmethod
    async def restartProcess(pName: str) -> bool:

        if utils.isRunning(pName):
            await utils.stopProcess(pName)

        retorno = await utils.startProcess(pName)

        return retorno

    @staticmethod
    def getSearchList(filtro: str) -> List[str]:
        try:
            lista = filtro.split(' ')

            lista = [item.strip() for item in lista]
            lista = [item for item in lista if len(item) > 0]

            return lista
        except:
            return [filtro]

    @staticmethod
    def applyManyFilters_itemProduct(filtro: str, produtos: List[comboProduto]) -> List[ft.dropdown.Option]:
        listaFiltro = utils.getSearchList(filtro)

        retorno = []

        for item in produtos:
            itemOk = True

            for item1 in listaFiltro:

                if item1 in item.DESCRICAO_PRODUTO:
                    continue

                itemOk = False

            if itemOk:
                retorno.append(item)

        return retorno
