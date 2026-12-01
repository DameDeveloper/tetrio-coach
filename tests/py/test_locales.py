"""4개 언어 locale 일관성: 키 집합 동일, 빈 값 없음, {placeholder} 보존 (모든 키, lab.* 포함)."""
import json
import re
from pathlib import Path

import pytest

LOC = Path(__file__).resolve().parents[2] / "locales"
LANGS = ("ko", "en", "ja", "zh")
PH = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
D = {c: json.loads((LOC / f"{c}.json").read_text(encoding="utf-8")) for c in LANGS}


def test_same_key_sets():
    base = set(D["ko"])
    for c in LANGS[1:]:
        assert set(D[c]) == base, (c, sorted(base ^ set(D[c]))[:10])


@pytest.mark.parametrize("lang", LANGS)
def test_no_empty_values(lang):
    assert not [k for k, v in D[lang].items() if not isinstance(v, str) or not v.strip()]


@pytest.mark.parametrize("lang", LANGS[1:])
def test_placeholders_preserved(lang):
    bad = [(k, PH.findall(D["ko"][k]), PH.findall(D[lang][k])) for k in D["ko"]
           if sorted(PH.findall(D["ko"][k])) != sorted(PH.findall(D[lang][k]))]
    assert not bad, bad[:5]


@pytest.mark.parametrize("lang", LANGS[1:])
def test_translations_are_not_copies_of_korean(lang):
    """lab.* 의 번역이 한글 원문 그대로 남은 키 비율이 낮아야 한다(고유명사/기호만인 항목은 예외)."""
    same = [k for k, v in D[lang].items() if k.startswith("lab.") and v == D["ko"][k] and re.search("[가-힣]", v)]
    assert len(same) <= 3, same[:10]


def test_lab_keys_used_by_webapp_exist():
    """webapp 소스에서 t('lab.xxx') 로 쓰는 정적 키가 ko 에 모두 있어야 한다(동적 키 'lab.key.'+x 등은 접두 검사)."""
    root = Path(__file__).resolve().parents[2] / "webapp" / "js"
    used = set()
    for f in root.rglob("*.js"):
        used |= set(re.findall(r"""\bt\(\s*['"](lab\.[A-Za-z0-9_.]+)['"]""", f.read_text(encoding="utf-8")))
    missing = sorted(k for k in used if not (any(x.startswith(k) for x in D["ko"]) if k.endswith(".") else k in D["ko"]))  # 끝이 '.' 이면 동적 키 접두
    assert not missing, missing[:20]
