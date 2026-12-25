"""The agent under test, and the only module its generated code can see.

CodeAct runs the model's code with this module's names in scope, so nothing
that gives an answer away (expected results, the task table) lives here.
"""

from __future__ import annotations

from pydantic import BaseModel

from nooa import Agent, CodeActStrategy, strategy
from nooa.config import CodeActConfig

PRICES = {"apple": 10, "pear": 20, "plum": 30}
STOCK = {"apple": 4, "pear": 0, "plum": 2}


class Price(BaseModel):
    """One item and its price."""

    item: str
    price: int


class Report(BaseModel):
    """Total price of the items and how many there were."""

    total: int
    count: int


class Inventory(BaseModel):
    """Value of the stock on hand and the items that have run out."""

    value: int
    out_of_stock: list[str]


class Line(BaseModel):
    """One line of an order."""

    item: str
    quantity: int
    subtotal: int


class Order(BaseModel):
    """An order: its lines and their total."""

    lines: list[Line]
    total: int


class Partial(BaseModel):
    """Total price of the items the shop sells, and the items it does not."""

    total: int
    skipped: list[str]


def make_agent_class(config: CodeActConfig) -> type[Agent]:
    """The agent class, with ``config`` on every generation method."""

    class ShopAgent(Agent):
        """You are a careful shop assistant."""

        def price(self, item: str) -> int:
            """Price of one item."""
            return PRICES[item]

        def stock(self, item: str) -> int:
            """How many of one item are on hand."""
            return STOCK[item]

        @strategy(CodeActStrategy(config=config))
        async def lookup(self, item: str) -> Price:
            """Report the price of the item, using self.price()."""
            ...

        @strategy(CodeActStrategy(config=config))
        async def summarize(self, items: list[str]) -> Report:
            """Add up the prices of the items with self.price() and report the total and the count."""
            ...

        @strategy(CodeActStrategy(config=config))
        async def inventory(self, items: list[str]) -> Inventory:
            """For each item multiply self.price() by self.stock(). Report the sum as value, and the items whose stock is 0 as out_of_stock, in the order given."""
            ...

        @strategy(CodeActStrategy(config=config))
        async def order(self, quantities: dict[str, int]) -> Order:
            """Build an order: one line per item with its quantity and its subtotal (quantity times self.price()), in the order given, and the total of the subtotals."""
            ...

        @strategy(CodeActStrategy(config=config))
        async def tolerant(self, items: list[str]) -> Partial:
            """Add up the prices of the items the shop sells. self.price() raises KeyError for an item the shop does not sell: leave those out of the total and list them in skipped, in the order given."""
            ...

    return ShopAgent
