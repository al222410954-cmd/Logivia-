import os
import sys

from app import create_app
from app.extensions import db
from app.seed import sembrar

app = create_app()

with app.app_context():
    db.create_all()
    sembrar(reset=__name__ == "__main__" and "--reset" in sys.argv, verbose=__name__ == "__main__")

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    print(f"\n  LOGIVIA disponible en http://{host}:{port}\n")
    app.run(host=host, port=port, debug=app.config.get("DEBUG", False), use_reloader=False)
