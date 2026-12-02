from datetime import datetime, time
import locale
import psutil
import os
import subprocess

class utils:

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
    def currencyFormat(_number: float):
        locale.setlocale(locale.LC_ALL, 'pt_BR')
        _number = locale.currency(_number, grouping=True)

        x = _number.split(' ')

        _sign = ''.join([item for item in x if len(utils.onlyNumbers(item)) == 0])
        _value = ''.join([item for item in x if len(utils.onlyNumbers(item)) > 0])

        if '-' in _value:
            _value = _value.replace('-', '')
            _sign = f'-{_sign}'

        return ''.join((_sign, _value))
    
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
