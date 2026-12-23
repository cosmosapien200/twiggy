"""Rules that only Genie needs, because they depend on what was said and shown in a chat.

The model decides what the user means. These decide what it may do about it, and they never look at
the meaning of any words.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from app.catalog.models import Dish
from app.catalog.service import unsafe_reason
from app.core.money import show_rupees
from app.genie.models import InputType
from app.orders.service import LARGE_ORDER_PAISE, BillFacts
from app.safety.types import Allergen, Diet

HANDS_FREE_WORDS = 3  # a noise or a stray "yes" must not place an order


@dataclass(frozen=True)
class ChatRules:
    """An allergy or diet said in the chat. They add to the profile's, and never loosen them."""

    allergens: frozenset[Allergen] = field(default_factory=frozenset)
    diet: Diet | None = None

    def why_unsafe(self, dish: Dish) -> str | None:
        return unsafe_reason(dish, self.diet or Diet.NONVEG, self.allergens)


def is_button_only(total_paise: int) -> bool:
    return total_paise > LARGE_ORDER_PAISE


def why_not_order(
    bill: BillFacts,
    shown_earlier: Sequence[BillFacts],
    shown_now: Sequence[BillFacts],
    input_type: InputType,
    text: str,
) -> str | None:
    """Why Genie can't place this order now, worded for the model. None means it can.

    shown_earlier has the bills from earlier messages of this chat, the latest last. shown_now has
    those from this message, which the user hasn't answered yet. A new bill for the same thing is
    fine: models often make one again just before ordering.
    """
    if is_button_only(bill.total_paise):
        return (
            f"Not placed. The total is {show_rupees(bill.total_paise)}. Above "
            f"{show_rupees(LARGE_ORDER_PAISE)}, only the user can place it, by pressing Place "
            "order on the bill card. Nothing they say can replace that. Tell them so"
        )
    same_place = [shown for shown in shown_earlier if shown.restaurant_id == bill.restaurant_id]
    agreed = same_place[-1] if same_place else None
    if agreed is None:
        return (
            "Not placed. The user hasn't had a chance to answer this bill, because it wasn't in "
            "an earlier message. Tell them the total, ask if you should place it, and end your "
            "message"
        )
    if any(
        shown.restaurant_id == bill.restaurant_id
        and shown.ordered_at
        and shown.ordered_at >= agreed.created_at
        for shown in (*shown_earlier, *shown_now)
    ):
        return (
            "Not placed. The user's yes was for an order that is already placed. This is a new "
            "one, so tell them its total, ask if you should place it, and end your message"
        )
    if (bill.quantities, bill.address) != (agreed.quantities, agreed.address) or (
        bill.total_paise > agreed.total_paise
    ):
        return (
            "Not placed. This bill is different from the one the user last saw. Tell them what "
            "changed and the new total, ask if you should place it, and end your message"
        )
    if input_type == InputType.HANDS_FREE and len(text.split()) < HANDS_FREE_WORDS:
        return (
            "Not placed. The user is talking hands-free, so a short yes isn't enough. Ask them to "
            'say "Yes, place the order"'
        )
    return None


def find_unsafe(rules: ChatRules, dishes: Collection[Dish]) -> dict[str, str]:
    """The dishes this chat's rules forbid, by id, with the reason."""
    return {dish.id: reason for dish in dishes if (reason := rules.why_unsafe(dish))}
