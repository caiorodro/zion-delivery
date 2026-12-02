import locale

class base:
    
    @staticmethod
    def onlyNumbers(self, _str):
        digits = '0123456789'
        retorno = ''

        for i in range(0, len(_str)):
            if _str[i: i+1] in digits:
                retorno += _str[i: i+1]

        return retorno
    
    @staticmethod
    def currency(_number):
        locale.setlocale(locale.LC_ALL, 'pt_BR')
        _number = locale.currency(_number, grouping=True)

        x = _number.split(' ')

        _sign = ''
        _value = ''

        for item in x:
            if len(base.onlyNumbers(item)) == 0:
                _sign = item
            elif len(base.onlyNumbers(item)) > 0:
                _value = item

        return ' '.join((_sign, _value)).strip()
