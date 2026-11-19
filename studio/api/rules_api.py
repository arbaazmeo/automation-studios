"""House rules: the instructions every new project starts with, and the block list."""

from fastapi import APIRouter
from pydantic import BaseModel

from studio import rules
from studio.rules import HouseRules

router = APIRouter(prefix="/api/rules", tags=["rules"])


class RulesView(BaseModel):
    house: HouseRules
    safe_rules: str  # always on, shown so you can see what's being added


@router.get("")
def get_rules() -> RulesView:
    return RulesView(house=rules.house_rules(), safe_rules=rules.SAFE_RULES)


@router.put("")
def put_rules(body: HouseRules) -> RulesView:
    return RulesView(house=rules.save_house_rules(body), safe_rules=rules.SAFE_RULES)
