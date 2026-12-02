import os

def find_file(search_path):

    routes = []

    for root, dirs, files in os.walk(search_path):

        routes.extend([
            os.path.join(root, file)
            for file in files
            if 'routepedido.py' in file.lower()
        ])

    specificFile = ''

    for route in routes:

        print(route)

        content = ''

        with open(route, 'r', encoding='utf-8') as file:
            content = file.read()

        if '/setordertointegrated' in content.lower():
            specificFile = route
            break

    print('Specific File:', specificFile)

find_file('c:\\Projetos')