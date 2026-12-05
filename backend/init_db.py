"""Inicializa la base de datos de LOGIVIA.

    python init_db.py           → crea tablas y datos demo (si está vacía)
    python init_db.py --reset   → borra todo y vuelve a crear los datos demo
"""
import sys

from app import create_app
from app.seed import sembrar

if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        sembrar(reset="--reset" in sys.argv)
