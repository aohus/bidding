"""월간 밴드 서비스의 순수 헬퍼."""
from datetime import datetime

from app.services.bid_strategy_service import KST, a_value_from_basis, window_bounds


def test_표본_기간은_6개월_전_1일부터_지금까지():
    assert window_bounds(datetime(2026, 12, 20, 9, 30, tzinfo=KST)) == ("202606010000", "202612200930")


def test_표본_기간이_연도를_넘어간다():
    assert window_bounds(datetime(2027, 3, 2, 4, 0, tzinfo=KST)) == ("202609010000", "202703020400")


def test_A값은_안전관리비_등_합계에_대상인_품질관리비_포함():
    data = {"sftyMngcst": "4064081", "rtrfundNon": "2425866", "mrfnHealthInsrprm": "3791734",
            "npnInsrprm": "5009941", "odsnLngtrmrcprInsrprm": "498233", "envCnsrvcst": "0",
            "qltyMngcstAObjYn": "Y", "qltyMngcst": "100", "smkpAmtYn": "N", "smkpAmt": "999"}
    assert a_value_from_basis(data) == 15_789_855 + 100


def test_A값_항목이_비어있거나_숫자가_아니면_0():
    assert a_value_from_basis({"sftyMngcst": "", "rtrfundNon": None, "npnInsrprm": "abc"}) == 0
