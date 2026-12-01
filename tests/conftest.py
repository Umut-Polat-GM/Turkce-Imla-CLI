import os
from pathlib import Path

# Testler, geliştiricinin makinesinde kurulu gerçek sözlükten etkilenmesin:
# varsayılan olarak sözlüksüz çalışılır; sözlük testleri küçük bir test sözlüğü kullanır.
os.environ["TURKCE_IMLA_SOZLUK"] = str(Path(__file__).parent / "data" / "sozluk-yok")

import pytest

from turkce_imla import build_checker


@pytest.fixture(scope="session")
def checker():
    return build_checker()


@pytest.fixture
def fix(checker):
    return lambda text: checker.fix(text).text


@pytest.fixture
def rule_ids(checker):
    return lambda text: [i.rule_id for i in checker.check(text)]
