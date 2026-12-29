"""Venture (Chance) cards. Each effect returns "roll" to keep the turn, "handled" if it set the phase itself,
or None to end the turn normally."""
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

from server.economy import MAX_WILD_SUITS, shop_value

if TYPE_CHECKING:
    from server.engine import Game
    from server.models import Player


@dataclass(frozen=True)
class Card:
    text: str
    effect: Callable[["Game", "Player"], str | None]
    optional: bool = False  # the player may decline it with Ⓑ


def _others(g, p):
    return [q for q in g.players.values() if q.id != p.id and not q.bankrupt]


def _collect_from_each(g, p, amount):
    for q in _others(g, p):
        paid = min(amount, max(0, q.cash))  # others can't be pushed into debt off their own turn
        q.cash -= paid
        g.give(p, paid)


def _pay_each(g, p, amount):
    for q in _others(g, p):
        g.take(p, amount)
        g.give(q, amount)


def _random_district(g):
    return g.rng.choice(sorted(g.board.districts))


def _wild(g, p):
    p.wild_suits = min(MAX_WILD_SUITS, p.wild_suits + 1)


def _buy_discount(g, p):
    d = min(g.board.districts.values(), key=lambda d: (d.stock_price, d.id))
    cost = 10 * d.stock_price // 2
    if p.cash < cost:
        from server.engine import GameError
        raise GameError("Not enough cash")
    g.take(p, cost)
    g.add_shares(p, d.id, 10)


def _buy_charm(g, p):
    if p.cash < 100:
        from server.engine import GameError
        raise GameError("Not enough cash")
    g.take(p, 100)
    _wild(g, p)


def _lose_suit(g, p):
    if p.suits:
        p.suits.remove(g.rng.choice(p.suits))


DECK = [
    Card("Tailwind! Roll the die again and move forward.", lambda g, p: "roll"),
    Card("Street festival bonus: receive 100G × your level.", lambda g, p: g.give(p, 100 * p.level)),
    Card("Roof repairs: pay 50G × your level.", lambda g, p: g.take(p, 50 * p.level)),
    Card("Found a wild suit card! It fills in any missing suit at the Bank.", lambda g, p: _wild(g, p)),
    Card("It's your birthday: collect 50G from every other player.", lambda g, p: _collect_from_each(g, p, 50)),
    Card("You treat everyone to lunch: pay 30G to every other player.", lambda g, p: _pay_each(g, p, 30)),
    Card("Underdog grant: the player in last place receives 300G.",
         lambda g, p: g.give(g.standings()[0], 300)),
    Card("Tax audit: the player in 1st place pays 10% of their ready cash.",
         lambda g, p: g.take(top := g.standings()[-1], max(0, top.cash) // 10)),
    Card("Renovation boom: all your shops gain 10% value.",
         lambda g, p: g.scale_shops([s for s in g.board.shops.values() if s.owner_id == p.id], 1.10)),
    Card("Market slump: every shop in a random district loses 10% value.",
         lambda g, p: g.scale_shops([g.board.shops[s] for s in g.board.districts[_random_district(g)].shop_ids], 0.90)),
    Card("Investor gift: receive 5 shares in a random district.",
         lambda g, p: g.add_shares(p, _random_district(g), 5)),
    Card("Express coach: warp straight to the Bank.", lambda g, p: g.warp_to_bank()),
    Card("Discount broker: buy 10 shares of the cheapest district at half price.", _buy_discount, optional=True),
    Card("Lucky charm seller: pay 100G for a wild suit card.", _buy_charm, optional=True),
    Card("Pickpocket! You lose one of your collected suits.", _lose_suit),
    Card("Shopkeepers' guild: receive 20G for every shop you own.",
         lambda g, p: g.give(p, 20 * sum(s.owner_id == p.id for s in g.board.shops.values()))),
    Card("Property boom: receive 5% of your total shop value.", lambda g, p: g.give(p, shop_value(g.board, p) // 20)),
    Card("Parking fine: pay 100G.", lambda g, p: g.take(p, 100)),
]


GRID_SIZE = 8


def line_bonus(grid: list[str | None], index: int) -> int:
    """Gold for straight lines through the newly claimed panel: 4 in a row 40G, 5-7 = 10G each + 50G, 8 = 200G."""
    owner, row, col, total = grid[index], index // GRID_SIZE, index % GRID_SIZE, 0
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        length = 1
        for sign in (1, -1):
            r, c = row + dr * sign, col + dc * sign
            while 0 <= r < GRID_SIZE and 0 <= c < GRID_SIZE and grid[r * GRID_SIZE + c] == owner:
                length += 1
                r, c = r + dr * sign, c + dc * sign
        if length == 8:
            total += 200
        elif length >= 5:
            total += 10 * length + 50
        elif length == 4:
            total += 40
    return total
