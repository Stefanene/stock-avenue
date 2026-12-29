import random

import pytest
from fastapi.testclient import TestClient

from server.economy import MAX_CASH, monopoly_multiplier, net_worth, salary, stock_price, toll
from server.engine import Game, GameError, load_board
from server.main import app
from server.models import Board, Phase, Tile, TileType
from server.room_manager import rooms
from server.ventures import DECK, line_bonus


class FixedRng(random.Random):
    """Real RNG (for shuffle/choice) but every die roll is n."""

    def __init__(self, n):
        super().__init__(0)
        self.n = n

    def randint(self, a, b):
        return self.n


def start_game(rng, players=("A",)):
    g = Game(load_board("lantern_bay"), rng=rng)
    ps = [g.add_player(n) for n in players]
    g.start()
    g.players = {p.id: p for p in ps}  # undo the random turn order so tests know who's first
    g.events.clear()
    return g, ps


def card(text_start):
    return next(c for c in DECK if c.text.startswith(text_start))


def toasts(g):
    return [p["message"] for e, p in g.events if e == "TOAST_ALERT"]


def walk(g, p, steps):
    g.rng.n = len(steps)
    g.roll(p.id)
    for t in steps:
        g.step(p.id, t)


def land(g, p, tile_id):
    """Drop the active player next to tile_id and walk one step onto it."""
    p.position_tile_id = next(n for n in g.board.tiles[tile_id].neighbors if g.board.tiles[n].type != TileType.BANK)
    p.previous_tile_id = None
    walk(g, p, [tile_id])
    g.confirm_landing(p.id)


# --- board + movement ---

def test_board_loads_and_links_both_ways():
    b = load_board("lantern_bay")
    assert len(b.tiles) == 34 and len(b.shops) == 23
    assert sorted(b.tiles["t12"].neighbors) == ["t11", "t13", "t33", "t34"] and b.tiles["t12"].type == TileType.CHANCE
    assert sorted(b.tiles["t08"].neighbors) == ["t07", "t09", "t20", "t21"] and b.tiles["t08"].type == TileType.ROLL_AGAIN
    assert all(0 <= t.x <= 1 and 0 <= t.y <= 1 for t in b.tiles.values())


def test_turn_order_is_shuffled_at_start():
    g = Game(load_board("lantern_bay"), rng=FixedRng(1))
    names = [g.add_player(n).name for n in "ABCD"]
    g.start()
    order = [p.name for p in g.players.values()]
    assert sorted(order) == names and order != names  # seed 0 happens to reorder them
    assert toasts(g) == ["Turn order: " + ", ".join(order)]


def test_walk_one_step_per_press_then_confirm():
    g, (p,) = start_game(FixedRng(2))
    g.roll(p.id)
    assert g.phase == Phase.MOVING and sorted(g.options()) == ["t16", "t18"]  # leaving the bank: any way
    g.step(p.id, "t18")
    assert g.options() == ["t01"] and g.steps_left == 1  # straight road still needs a press
    with pytest.raises(GameError):
        g.step(p.id, "t10")
    g.step(p.id, "t01")
    assert g.phase == Phase.CONFIRM_LANDING
    with pytest.raises(GameError):
        g.step(p.id, "t02")  # out of steps


def test_back_rewinds_to_start():
    g, (p,) = start_game(FixedRng(3))
    walk(g, p, ["t18", "t01", "t02"])
    g.undo(p.id)  # B on the landing prompt
    assert (p.position_tile_id, p.previous_tile_id, g.steps_left, g.phase) == ("t01", "t18", 1, Phase.MOVING)
    g.step(p.id, "t18")  # pressing toward where you came from also undoes
    g.undo(p.id)
    assert (p.position_tile_id, p.previous_tile_id, g.steps_left) == ("t17", None, 3)
    with pytest.raises(GameError, match="start"):
        g.undo(p.id)


def test_no_u_turn_at_crossing():
    g, (p,) = start_game(FixedRng(1))
    p.previous_tile_id, p.position_tile_id = "t07", "t08"
    g.roll(p.id)
    assert sorted(g.options()) == ["t09", "t20", "t21"]


def test_dead_end_forces_u_turn():
    tiles = {
        "a": Tile(id="a", x=0, y=0, type=TileType.BANK, neighbors=["b"]),
        "b": Tile(id="b", x=1, y=0, type=TileType.ARCADE, neighbors=["a", "c"]),
        "c": Tile(id="c", x=2, y=0, type=TileType.ARCADE, neighbors=["b"]),
    }
    g = Game(Board(name="tiny", tiles=tiles, shops={}, districts={}), rng=FixedRng(3))
    p = g.add_player("A")
    g.start()
    walk(g, p, ["b", "c", "b"])  # forward U-turn at the dead end, not an undo
    assert p.position_tile_id == "b" and g.phase == Phase.CONFIRM_LANDING and g.path == ["a", "b", "c", "b"]


def test_roll_again_tile_keeps_the_turn():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    a.previous_tile_id, a.position_tile_id = "t06", "t07"
    walk(g, a, ["t08"])
    g.confirm_landing(a.id)
    assert g.active is a and g.phase == Phase.AWAITING_ROLL
    walk(g, a, ["t09"])
    g.confirm_landing(a.id)
    g.dismiss(a.id)  # pass on buying
    assert g.active is b


def test_out_of_turn_actions_rejected():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    with pytest.raises(GameError):
        g.roll(b.id)
    g.roll(a.id)
    with pytest.raises(GameError):
        g.step(b.id, "t16")
    with pytest.raises(GameError):
        g.dismiss(b.id)


def test_room_caps_at_four_and_locks_after_start():
    g = Game(load_board("lantern_bay"))
    for name in "ABCD":
        g.add_player(name)
    with pytest.raises(GameError, match="full"):
        g.add_player("E")
    g2 = Game(load_board("lantern_bay"))
    g2.add_player("A")
    g2.start()
    with pytest.raises(GameError, match="started"):
        g2.add_player("B")


# --- shops ---

def test_monopoly_multiplier_domination_and_toll():
    assert [monopoly_multiplier(n, 5) for n in (1, 2, 3, 4, 5)] == [1.0, 1.5, 2.0, 2.0, 3.0]
    b = load_board("lantern_bay")
    hotel = b.shops["s_t11"]  # Grand Hotel 400, purple (5 shops)
    assert toll(b, hotel) == 0
    hotel.owner_id = "a"
    assert toll(b, hotel) == 80
    for s in ("s_t09", "s_t10"):
        b.shops[s].owner_id = "a"
    assert toll(b, hotel) == 160
    for s in ("s_t20", "s_t34"):
        b.shops[s].owner_id = "a"
    assert toll(b, hotel) == 240  # domination: x3


def test_buy_rent_dividends_and_buyout():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    land(g, a, "t11")
    assert g.prompt() == {"prompt_type": "BUY_SHOP", "shop_id": "s_t11"}
    g.buy_shop(a.id)
    assert g.board.shops["s_t11"].owner_id == a.id and a.cash == 1100 and g.active is b
    a.stocks = {"d_purple": 20}
    land(g, b, "t11")
    assert b.cash == 1420 and a.cash == 1100 + 80 + 80 * 20 // 200  # rent + dividend
    assert g.phase == Phase.AWAITING_ROLL  # 1420 < 5 x 400: no buyout offer

    land(g, a, "t16")  # a's turn: pass on Tea House
    g.dismiss(a.id)
    b.cash = 2500
    land(g, b, "t11")
    assert g.prompt() == {"prompt_type": "BUYOUT", "shop_id": "s_t11", "price": 2000}
    g.buyout(b.id)
    assert g.board.shops["s_t11"].owner_id == b.id and b.cash == 2500 - 80 - 2000


def test_buy_with_stocks_backing_then_sell_off_debt():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    a.cash, a.stocks = 300, {"d_blue": 10}  # 300 cash + 330 in stocks covers a 400G shop
    land(g, a, "t11")
    g.buy_shop(a.id)
    assert a.cash == -100 and g.phase == Phase.DEBT
    items = g.prompt()["items"]
    assert {"kind": "stock", "id": "d_blue", "label": "4 Tidewater shares", "value": 132} in items
    assert {"kind": "shop", "id": "s_t11", "label": "Grand Hotel", "value": 300} in items
    with pytest.raises(GameError):
        g.dismiss(a.id)  # debt can't be closed
    g.debt_sell(a.id, "stock", "d_blue")
    assert a.cash == 32 and a.stocks == {"d_blue": 6} and g.active is b


def test_cant_afford_shop_ends_turn():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    a.cash = 50
    land(g, a, "t11")
    assert g.phase == Phase.AWAITING_ROLL and g.active is b and g.board.shops["s_t11"].owner_id is None


def test_invest_caps_grow_with_district_ownership():
    g, (a,) = start_game(FixedRng(1))
    g.board.shops["s_t11"].owner_id = a.id
    g.board.shops["s_t10"].owner_id = a.id
    g.board.shops["s_t02"].owner_id = a.id  # red, not offered
    land(g, a, "t11")
    assert g.prompt()["shops"] == {"s_t10": 900, "s_t11": 800}  # base x (1 + 2 owned) minus current value
    for bad in (("s_t02", 100), ("s_t11", 801), ("s_t11", -5), ("s_t11", "100"), ("s_t11", 0)):
        with pytest.raises(GameError):
            g.invest(a.id, *bad)
    g.invest(a.id, "s_t10", 250)
    assert g.board.shops["s_t10"].current_value == 700 and a.cash == 1250
    g.board.shops["s_t09"].owner_id = a.id
    land(g, a, "t11")
    assert g.prompt()["shops"]["s_t11"] == 999  # 400 x 4 - 400 = 1200, but max 999 per turn


# --- suits, the Bank, stocks ---

def test_suits_collected_while_passing_and_undo_returns_them():
    g, (p,) = start_game(FixedRng(1))
    p.position_tile_id, p.previous_tile_id = "t14", "t13"
    walk(g, p, ["t15", "t16"])
    assert p.suits == ["heart"]
    g.undo(p.id)
    g.undo(p.id)
    assert p.suits == []


def test_promotion_popup_then_market_then_end():
    g, (p,) = start_game(FixedRng(1))
    g.board.shops["s_t11"].owner_id = p.id
    p.cash -= 400
    p.suits = ["spade", "heart", "club"]
    p.wild_suits = 1  # fills in the missing diamond
    p.position_tile_id, p.previous_tile_id = "t16", "t15"
    walk(g, p, ["t17"])
    assert salary(g.board, p, 1) == 250 + 150 * 1 + 400 // 10
    assert p.level == 2 and p.suits == [] and p.wild_suits == 0 and p.cash == 1100 + 440
    assert g.prompt() == {"prompt_type": "BANK_REWARD", "level": 2, "base": 250, "promotion": 150,
                          "shop_bonus": 40, "total": 440, "wilds_used": 1}
    g.dismiss(p.id)
    assert g.prompt()["prompt_type"] == "STOCKS" and g.prompt()["at_bank"]
    g.dismiss(p.id)
    assert g.phase == Phase.AWAITING_ROLL


def test_passing_bank_opens_market_and_locks_undo():
    g, (p,) = start_game(FixedRng(3))
    p.position_tile_id, p.previous_tile_id = "t16", "t15"
    g.roll(p.id)
    g.step(p.id, "t17")
    assert g.phase == Phase.TRADE_STOCKS and p.level == 1  # no promotion without suits
    with pytest.raises(GameError):
        g.undo(p.id)
    g.dismiss(p.id)
    assert g.phase == Phase.MOVING and g.steps_left == 2 and g.back_tile() is None
    assert sorted(g.options()) == ["t16", "t18"]  # on the Bank you may pick any direction


def test_stock_trading_rules_and_price_drift():
    g, (p,) = start_game(FixedRng(1))
    blue = g.board.districts["d_blue"]
    assert blue.stock_price == stock_price(g.board, blue) == (300 + 340 + 280 + 420) // 40  # 33
    p.position_tile_id, p.previous_tile_id = "t16", "t15"
    walk(g, p, ["t17"])
    for bad in (("d_nope", 1), ("d_blue", 0), ("d_blue", "5"), ("d_blue", True), ("d_blue", -1), ("d_blue", 100)):
        with pytest.raises(GameError):
            g.trade_stock(p.id, *bad)
    g.trade_stock(p.id, "d_blue", 9)
    assert p.cash == 1500 - 9 * 33 and blue.stock_price == 33  # under drift size
    g.trade_stock(p.id, "d_blue", 10)
    assert blue.stock_price == 34 and net_worth(g.board, p) == p.cash + 19 * 34
    g.dismiss(p.id)
    assert g.prompt() == {"prompt_type": "ROLL", "can_sell": True}
    g.open_stocks(p.id)
    with pytest.raises(GameError, match="Bank"):
        g.trade_stock(p.id, "d_blue", 1)
    g.trade_stock(p.id, "d_blue", -19)
    assert p.stocks == {} and blue.stock_price == 33
    g.dismiss(p.id)
    assert g.phase == Phase.AWAITING_ROLL


def test_investing_raises_stock_price():
    g, (p,) = start_game(FixedRng(1))
    g.board.shops["s_t11"].owner_id = p.id
    before = g.board.districts["d_purple"].stock_price
    land(g, p, "t11")
    g.invest(p.id, "s_t11", 400)
    assert g.board.districts["d_purple"].stock_price == before + 8  # +400 over 5 shops / 10


def test_reaching_target_at_bank_wins():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    g.target_worth = 6000
    a.cash = 6500
    a.position_tile_id, a.previous_tile_id = "t16", "t15"
    walk(g, a, ["t17"])
    assert g.phase == Phase.GAME_OVER and g.winner_id == a.id
    with pytest.raises(GameError):
        g.roll(b.id)


def test_cash_is_capped():
    g, (p,) = start_game(FixedRng(1))
    g.give(p, 2_000_000)
    assert p.cash == MAX_CASH


# --- ventures, arcade ---

def test_line_bonus():
    grid = [None] * 64
    for i in range(3):
        grid[i] = "a"
    assert line_bonus(grid, 2) == 0
    grid[3] = "a"
    assert line_bonus(grid, 3) == 40
    grid[4] = "a"
    assert line_bonus(grid, 4) == 100
    for i in range(8):
        grid[i] = "a"
    assert line_bonus(grid, 7) == 200
    diag = [None] * 64
    for i in range(4):
        diag[i * 9] = "b"
    assert line_bonus(diag, 27) == 40


def test_landing_on_chance_or_suit_draws_a_card():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    land(g, a, "t12")
    assert g.phase == Phase.VENTURE
    for bad in (-1, 64, "3", True):
        with pytest.raises(GameError):
            g.pick_venture(a.id, bad)
    g.pick_venture(a.id, 0)
    assert g.venture_grid[0] == a.id and g.phase == Phase.VENTURE_CARD
    with pytest.raises(GameError):
        g.pick_venture(a.id, 1)
    g.card = card("Street festival")
    g.resolve_card(a.id, accept=True)
    assert a.cash == 1600 and g.active is b
    land(g, b, "t15")  # heart square: suit + card
    assert "heart" in b.suits and g.phase == Phase.VENTURE
    with pytest.raises(GameError):
        g.pick_venture(b.id, 0)  # already claimed


def test_cards_roll_again_optional_and_others():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    land(g, a, "t12")
    g.pick_venture(a.id, 10)
    g.card = card("Tailwind")
    g.resolve_card(a.id, accept=True)
    assert g.active is a and g.phase == Phase.AWAITING_ROLL
    land(g, a, "t12")
    g.pick_venture(a.id, 11)
    g.card = card("Lucky charm")
    g.dismiss(a.id)  # optional: B declines
    assert a.wild_suits == 0 and a.cash == 1500 and g.active is b
    land(g, b, "t12")
    g.pick_venture(b.id, 12)
    g.card = card("It's your birthday")
    g.resolve_card(b.id, accept=True)
    assert b.cash == 1550 and a.cash == 1450


def test_tie_breaks_and_underdog_card():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    assert [p.name for p in g.standings()] == ["A", "B"]  # tie: earlier in turn order ranks lower
    land(g, a, "t12")
    g.pick_venture(a.id, 20)
    g.card = card("Underdog")
    g.resolve_card(a.id, accept=True)
    assert a.cash == 1800


def test_warp_card_goes_through_bank():
    g, (p,) = start_game(FixedRng(1))
    land(g, p, "t12")
    g.pick_venture(p.id, 30)
    g.card = card("Express coach")
    g.resolve_card(p.id, accept=True)
    assert p.position_tile_id == "t17" and g.phase == Phase.TRADE_STOCKS
    g.dismiss(p.id)
    assert g.phase == Phase.AWAITING_ROLL


def test_arcade_slots():
    g, (a, b) = start_game(FixedRng(1), players=("A", "B"))
    land(g, a, "t07")
    assert g.prompt() == {"prompt_type": "ARCADE", "result": None}
    g.rng.choices = lambda population, weights: ["seven"]
    g.spin_arcade(a.id)
    assert a.cash == 2000 and g.prompt()["result"] == {"reels": ["seven"] * 3, "prize": "Triple 7! +500G"}
    with pytest.raises(GameError):
        g.spin_arcade(a.id)
    g.dismiss(a.id)
    assert g.active is b


# --- debt + bankruptcy ---

def test_bankruptcy_ends_game_highest_worth_wins():
    g, (a, b, c) = start_game(FixedRng(1), players=("A", "B", "C"))
    g.board.shops["s_t11"].owner_id = b.id
    b.cash, c.cash, a.cash = 700, 1100, 10  # b: 700 + 400 shop
    land(g, a, "t11")  # 80 rent with nothing to sell
    assert a.bankrupt and g.phase == Phase.GAME_OVER
    assert g.winner_id == b.id  # 780 + 400 beats c's 1100
    g2, (x, y) = start_game(FixedRng(1), players=("X", "Y"))
    assert g2.standings()[-1] is y  # tie goes to whoever plays later


def test_websocket_flow():
    client = TestClient(app)
    with client.websocket_connect("/ws") as host:
        host.send_json({"event": "CREATE_ROOM", "payload": {}})
        code = receive_until(host, "STATE_SYNC")["payload"]["room_code"]
        rooms[code].game.rng = FixedRng(1)
        with client.websocket_connect("/ws") as phone:
            phone.send_json({"event": "JOIN_ROOM", "payload": {"room_code": code.lower(), "name": "Alex"}})
            receive_until(phone, "JOINED")
            host.send_json({"event": "START_GAME", "payload": {}})
            assert receive_until(phone, "PLAYER_PROMPT")["payload"]["prompt_type"] == "ROLL"
            phone.send_json({"event": "ROLL_DICE", "payload": {}})
            assert receive_until(phone, "DICE_ROLLED")["payload"]["value"] == 1
            assert receive_until(phone, "PLAYER_PROMPT")["payload"]["prompt_type"] == "MOVE"
            phone.send_json({"event": "SELECT_TILE", "payload": {"tile_id": "t16"}})
            assert receive_until(phone, "PLAYER_PROMPT")["payload"]["prompt_type"] == "CONFIRM_LANDING"
            phone.send_json({"event": "CONFIRM_LANDING", "payload": {}})
            assert receive_until(phone, "PLAYER_PROMPT")["payload"] == {"prompt_type": "BUY_SHOP", "shop_id": "s_t16"}
            phone.send_json({"event": "BUY_SHOP", "payload": {}})
            assert "bought Tea House" in receive_until(phone, "TOAST_ALERT")["payload"]["message"]
            state = receive_until(phone, "STATE_SYNC")["payload"]
            me = state["players"][0]
            assert state["board"]["shops"]["s_t16"]["owner_id"] == me["id"]
            assert (me["cash"], me["net_worth"], state["tolls"]["s_t16"]) == (1410, 1500, 18)
            phone.send_json({"event": "DISMISS", "payload": {}})  # nothing open
            assert receive_until(phone, "ERROR")["payload"]["message"] == "Nothing to close"


def receive_until(ws, event):
    while (msg := ws.receive_json())["event"] != event:
        pass
    return msg
