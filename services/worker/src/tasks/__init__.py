"""Task modules for Celery autodiscovery."""
from __future__ import annotations

from . import data_tasks  # noqa: F401
from . import historical_data  # noqa: F401
from . import historical_writer  # noqa: F401
from . import maintenance_tasks  # noqa: F401
from . import notification_tasks  # noqa: F401
from . import order_tasks  # noqa: F401
from . import ml_tasks  # noqa: F401
from . import simulation_tasks  # noqa: F401
from . import daily_narrative  # noqa: F401
from . import compliance_report  # noqa: F401
