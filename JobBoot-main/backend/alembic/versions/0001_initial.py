"""initial schema (bootstrap)

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-15

Base historique : les tables etaient creees par Base.metadata.create_all()
(+ ALTER TABLE ad hoc dans app/database.py pour les bases existantes).
Cette migration fige ce schema comme point de depart Alembic ; les bases
existantes doivent etre pointee avec `alembic stamp head` apres creation
des tables par l'application. Les changements futurs passent par ici.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    import os
    import sys

    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    backend_parent = os.path.dirname(backend_dir)
    # env.py a deja ajoute backend/ a sys.path ; on reconstruit depuis ce fichier.
    sys.path.insert(0, os.path.join(backend_parent, "backend"))
    sys.path.insert(0, backend_dir)

    from app.database import Base
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    import os
    import sys

    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(os.path.dirname(backend_dir), "backend"))
    sys.path.insert(0, backend_dir)

    from app.database import Base
    from app import models  # noqa: F401

    Base.metadata.drop_all(bind=op.get_bind())
