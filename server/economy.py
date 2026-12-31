from server.models import Board, District, Player, Shop

MAX_CASH = 999_999
TOLL_RATE = 0.20
DOMINATION_MULTIPLIER = 3.0  # owning every shop in a district
MAX_INVEST_PER_TURN = 999
MAX_SHARES_PER_TRADE = 99
DRIFT_TRADE_SIZE = 10        # trading this many shares at once moves the price by 1
DEBT_SALE_RATE = 0.75        # the Bank pays 75% of a shop's value when you sell to cover debt
BASE_SALARY = 250
BOON_RATE = 0.20             # Boon square: commission on every rent payment until your next turn
MAX_WILD_SUITS = 9
ALL_SUITS = {"spade", "heart", "diamond", "club"}


def owned_in_district(board: Board, owner_id: str, district_id: str) -> int:
    return sum(s.owner_id == owner_id for s in board.shops.values() if s.district_id == district_id)


def dominates(board: Board, shop: Shop) -> bool:
    size = len(board.districts[shop.district_id].shop_ids)
    return shop.owner_id is not None and size > 1 and owned_in_district(board, shop.owner_id, shop.district_id) == size


def monopoly_multiplier(owned: int, district_size: int) -> float:
    if owned == district_size and district_size > 1:
        return DOMINATION_MULTIPLIER
    return 2.0 if owned >= 3 else 1.5 if owned == 2 else 1.0


def toll(board: Board, shop: Shop) -> int:
    if shop.owner_id is None:
        return 0
    owned = owned_in_district(board, shop.owner_id, shop.district_id)
    return int(shop.current_value * TOLL_RATE * monopoly_multiplier(owned, len(board.districts[shop.district_id].shop_ids)))


def max_value(board: Board, shop: Shop) -> int:
    """Max capital: owning more of the district lets its shops grow bigger; domination adds a lot more."""
    owned = owned_in_district(board, shop.owner_id, shop.district_id) if shop.owner_id else 1
    return shop.base_value * (1 + owned) + (2 * shop.base_value if dominates(board, shop) else 0)


def invest_room(board: Board, shop: Shop, cash: int) -> int:
    """How much can still go into this shop this turn."""
    return max(0, min(cash, MAX_INVEST_PER_TURN, max_value(board, shop) - shop.current_value))


def stock_price(board: Board, district: District) -> int:
    values = [board.shops[s].current_value for s in district.shop_ids]
    if not values:
        return 5
    return max(5, sum(values) // (10 * len(values)) + district.drift)


def refresh_stock_prices(board: Board) -> None:
    for d in board.districts.values():
        d.stock_price = stock_price(board, d)


def dividend(rent: int, shares: int) -> int:
    """Paid by the Bank to each stockholder when rent is paid in their district."""
    return rent * shares // 200


def shop_value(board: Board, player: Player) -> int:
    return sum(s.current_value for s in board.shops.values() if s.owner_id == player.id)


def stock_value(board: Board, player: Player) -> int:
    return sum(qty * board.districts[d].stock_price for d, qty in player.stocks.items())


def salary(board: Board, player: Player, level_before: int) -> int:
    """Promotion pay: base + 150G per level held before promoting + 10% of shop value."""
    return BASE_SALARY + 150 * level_before + shop_value(board, player) // 10


def net_worth(board: Board, player: Player) -> int:
    return player.cash + shop_value(board, player) + stock_value(board, player)
