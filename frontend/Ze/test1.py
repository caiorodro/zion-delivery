import glob
import os

dirSaidas = os.path.join(
    os.getcwd(),
    'saida'
)

def getContentFile(_file: str) -> str:
    content = ''
    with open(_file, 'r', encoding='utf-8') as fi:
        content = fi.read()

    return content

files = list(filter(os.path.isfile, glob.glob(f'{dirSaidas}\*')))

files.sort(key=os.path.getctime, reverse=True) 

saidas = [getContentFile(saida) for saida in files if saida.endswith('.txt')]

for file in files:
    try:
        os.remove(file)
    except:
        pass
