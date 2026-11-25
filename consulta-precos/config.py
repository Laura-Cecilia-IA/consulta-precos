"""Configurações centrais da aplicação.

Todos os caminhos podem ser sobrescritos por variáveis de ambiente, o que
permite rodar os testes automatizados em pastas temporárias sem tocar no
banco de dados real.
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    # Pasta de dados (banco SQLite, certificados etc.)
    DATA_DIR = os.environ.get("PRECOS_DATA_DIR", os.path.join(BASE_DIR, "data"))
    DATABASE = os.environ.get("PRECOS_DATABASE", os.path.join(DATA_DIR, "precos.db"))
    BACKUP_DIR = os.environ.get("PRECOS_BACKUP_DIR", os.path.join(BASE_DIR, "backups"))
    UPLOAD_DIR = os.environ.get("PRECOS_UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))

    # Limite de upload (planilhas e backups): 50 MB
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024

    # Agendador de backup automático (pode ser desligado nos testes)
    BACKUP_SCHEDULER = os.environ.get("PRECOS_BACKUP_SCHEDULER", "1") == "1"
    BACKUP_CHECK_INTERVAL_SECONDS = 60

    # Tempo de validade de uma prévia de importação não confirmada (horas)
    IMPORT_PREVIEW_TTL_HOURS = 6

    JSON_SORT_KEYS = False
    SECRET_KEY = os.environ.get("PRECOS_SECRET_KEY", "precos-local")
