"""AegisOps database table initialization script.
Usage: .venv\Scripts\python init_db.py
"""

import sys
sys.path.insert(0, 'src')

from aegisops.models import (
    Alert, Diagnosis, Decision, Rule, CaseLibrary, AuditLog
)
from aegisops.db.base import Base
from sqlalchemy import create_engine

sync_url = 'postgresql://aegisops:aegisops@localhost:5432/aegisops'
sync_engine = create_engine(sync_url)
Base.metadata.create_all(bind=sync_engine)

print('Tables created successfully!')
print('Tables:', list(Base.metadata.tables.keys()))
