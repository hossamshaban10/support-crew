"""إعداد الاختبارات: قاعدة مؤقتة، بيانات مزروعة مرة واحدة، وحالة نظيفة قبل كل اختبار."""
import os
import tempfile
from pathlib import Path

_DB = os.path.join(tempfile.gettempdir(), "support_tests_v2.db")
if os.path.exists(_DB):
    os.remove(_DB)
os.environ["DB_PATH"] = _DB
os.environ["ALLOW_DB_RESET"] = "1"
os.environ["REVIEWER_KEY"] = "test-key"
os.environ["CRON_SECRET"] = "test-cron"
os.environ["LLM_PROVIDER"] = "offline"

import pytest  # noqa: E402

from app import db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _ready():
    db.ensure_ready()
    yield


@pytest.fixture(autouse=True)
def _clean():
    db.reset_state()
    yield


@pytest.fixture
def user_c1():
    db.set_session("t-user", "C1")
    return "t-user"


@pytest.fixture
def user_c2():
    db.set_session("t-user2", "C2")
    return "t-user2"
