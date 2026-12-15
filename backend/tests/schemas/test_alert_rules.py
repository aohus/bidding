"""저장검색별 알림 개인 규칙 (AlertRules) 검증."""
import pytest
from pydantic import ValidationError

from app.schemas.alert import AlertRules, RULE_MAX_ITEMS, RULE_MAX_ITEM_LENGTH


def test_defaults_are_empty():
    rules = AlertRules()
    assert rules.model_dump() == {
        "jntcontrctAllowedRgns": [],
        "mainCnstyInclude": [],
        "mainCnstyExclude": [],
        "industryInclude": [],
        "excludeDocKeywords": [],
    }
    assert rules.is_empty()


def test_strips_drops_blank_and_dedupes_preserving_order():
    rules = AlertRules(excludeDocKeywords=[" 사전조사 ", "", "실태조사", "사전조사", "  "])
    assert rules.excludeDocKeywords == ["사전조사", "실태조사"]
    assert not rules.is_empty()


def test_user_example_rules():
    rules = AlertRules(
        jntcontrctAllowedRgns=["경기"],
        excludeDocKeywords=["사전조사", "실태조사"],
        mainCnstyInclude=["조경식재공사", "나무병원"],
        mainCnstyExclude=["조경시설물"],
        industryInclude=["조경"],
    )
    assert rules.industryInclude == ["조경"]


def test_rejects_unknown_keys():
    with pytest.raises(ValidationError):
        AlertRules(unknownRule=["x"])


@pytest.mark.parametrize(
    "value",
    [
        ["x"] * 0 + [f"k{i}" for i in range(RULE_MAX_ITEMS + 1)],
        ["가" * (RULE_MAX_ITEM_LENGTH + 1)],
        "사전조사",  # 리스트가 아님
        [1, 2],
    ],
)
def test_rejects_bad_lists(value):
    with pytest.raises(ValidationError):
        AlertRules(excludeDocKeywords=value)
