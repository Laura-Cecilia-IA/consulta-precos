"""Ponto de entrada para hospedagem na internet (PythonAnywhere ou outro servidor WSGI).

No PythonAnywhere, o arquivo WSGI da aba "Web" deve conter apenas:

    import sys
    sys.path.insert(0, "/home/SEU_USUARIO/consulta-precos")
    from wsgi import application
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app  # noqa: E402

application = create_app({
    "ATRAS_DE_PROXY": True,          # o HTTPS é feito pelo servidor da hospedagem
    "SESSION_COOKIE_SECURE": True,   # cookie de login só trafega por HTTPS
})
