import itertools
import json
import math
import random
import uuid
from pathlib import Path

from server.economy import (ALL_SUITS, BASE_SALARY, BOON_RATE, DEBT_SALE_RATE, DRIFT_TRADE_SIZE, MAX_CASH, MAX_SHARES_PER_TRADE,
                            MAX_WILD_SUITS, dividend, invest_room, max_value, net_worth, refresh_stock_prices, salary,
                            stock_value, toll)
from server.ventures import DECK, GRID_SIZE, line_bonus
from server.models import Board, District, Phase, Player, Shop, Tile, TileType

BOARDS = Path(__file__).parent.parent / "boards"
MAX_PLAYERS = 4
MAX_ROLL = 6
DPAD = {"right": 0.0, "down": math.pi / 2, "left": math.pi, "up": -math.pi / 2}  # screen angles (y grows down)
COLORS = ["#ff3d8b", "#00c2ff", "#a3e635", "#ffb703"]  # chosen to stand apart from the district colors
DEFAULT_TARGET = 10000
MIN_TARGET, MAX_TARGET = 6000, 999_000
BUYOUT_FACTOR = 5
# Lucky Slots: (weight, reel symbols, prize). Prizes scale with level like the rules' arcade.
SLOTS = [(4, "seven"), (22, "coin"), (10, "star"), (10, "chart"), (54, None)]
REEL_SYMBOLS = ["seven", "coin", "star", "chart"]


class GameError(Exception):
    """A rejected action; the message is shown to the player."""


def list_boards() -> dict[str, str]:
    """board_id -> display name, for every boards/*.json."""
    return {f.stem: json.loads(f.read_text())["name"] for f in sorted(BOARDS.glob("*.json"))}


def load_board(board_id: str) -> Board:
    """Read boards/<id>.json: grid x/y get normalized to 0-1 (keeping aspect), paths become two-way links."""
    data = json.loads((BOARDS / f"{board_id}.json").read_text())
    xs, ys = [t["x"] for t in data["tiles"]], [t["y"] for t in data["tiles"]]
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1
    tiles, shops = {}, {}
    for t in data["tiles"]:
        tile = Tile(
            id=t["id"],
            x=round((t["x"] - min(xs)) / span, 4),
            y=round((t["y"] - min(ys)) / span, 4),
            type=t["type"],
            neighbors=[],
            district_id=t.get("district_id"),
            suit=t.get("suit"),
        )
        if tile.type == TileType.SHOP:
            tile.shop_id = f"s_{tile.id}"
            shops[tile.shop_id] = Shop(
                id=tile.shop_id, name=t["name"], district_id=t["district_id"],
                base_value=t["value"], current_value=t["value"],
            )
        tiles[tile.id] = tile
    for path in data["paths"]:
        for a, b in itertools.pairwise(path):
            for src, dst in ((a, b), (b, a)):
                if dst not in tiles[src].neighbors:
                    tiles[src].neighbors.append(dst)
    districts = {
        d["id"]: District(**d, shop_ids=[s.id for s in shops.values() if s.district_id == d["id"]])
        for d in data["districts"]
    }
    if sum(t.type == TileType.BANK for t in tiles.values()) != 1:
        raise ValueError(f"{board_id}: board needs exactly one bank")
    if crowded := [t.id for t in tiles.values() if len(t.neighbors) > len(DPAD)]:
        raise ValueError(f"{board_id}: more roads than D-pad directions at {crowded}")
    if lonely := [t.id for t in tiles.values() if not t.neighbors]:
        raise ValueError(f"{board_id}: tiles not on any path: {lonely}")
    if stray := {s.district_id for s in shops.values()} - districts.keys():
        raise ValueError(f"{board_id}: unknown districts: {stray}")
    board = Board(name=data["name"], tiles=tiles, shops=shops, districts=districts)
    refresh_stock_prices(board)
    return board


class Game:
    def __init__(self, board: Board, rng: random.Random | None = None):
        self.board = board
        self.players: dict[str, Player] = {}  # insertion order = turn order (shuffled at start)
        self.phase = Phase.LOBBY
        self.turn = 0
        self.steps_left = 0
        self.path: list[str] = []          # tiles walked this turn, for undo
        self.gains: list[str | None] = []  # suit newly collected on each path tile, so undo can take it back
        self.path_start_prev: str | None = None
        self.trade_at_bank = False
        self.reward: dict | None = None    # promotion breakdown shown in the Bank popup
        self.venture_grid: list[str | None] = [None] * GRID_SIZE ** 2
        self.card = None                   # Card drawn this turn
        self.arcade_result: dict | None = None
        self.target_worth = DEFAULT_TARGET
        self.winner_id: str | None = None
        self.events: list[tuple[str, dict]] = []  # broadcast to host + phones, drained by the room after each action
        self.rng = rng or random.Random()
        self.start_tile = next(t.id for t in board.tiles.values() if t.type == TileType.BANK)

    @property
    def active(self) -> Player | None:
        if self.phase == Phase.LOBBY or not self.players:
            return None
        return list(self.players.values())[self.turn]

    def say(self, message: str) -> None:
        self.events.append(("TOAST_ALERT", {"message": message}))

    # --- money helpers (all gains respect the cash cap) ---

    def give(self, p: Player, amount: int) -> None:
        p.cash = min(MAX_CASH, p.cash + amount)

    def take(self, p: Player, amount: int) -> None:
        p.cash -= amount  # may go negative; resolved by the DEBT phase at the end of the turn

    def add_shares(self, p: Player, district_id: str, qty: int) -> None:
        p.stocks[district_id] = p.stocks.get(district_id, 0) + qty
        if not p.stocks[district_id]:
            del p.stocks[district_id]
        if abs(qty) >= DRIFT_TRADE_SIZE:
            self.board.districts[district_id].drift += 1 if qty > 0 else -1
        refresh_stock_prices(self.board)

    def scale_shops(self, shops: list[Shop], factor: float) -> None:
        for s in shops:
            s.current_value = max(1, int(s.current_value * factor))
        refresh_stock_prices(self.board)

    def standings(self) -> list[Player]:
        """Lowest to highest net worth; on ties, earlier in turn order ranks lower."""
        alive = [p for p in self.players.values() if not p.bankrupt]
        order = list(self.players)
        return sorted(alive, key=lambda p: (net_worth(self.board, p), order.index(p.id)))

    # --- lobby ---

    def add_player(self, name: str) -> Player:
        if self.phase != Phase.LOBBY:
            raise GameError("Game already started")
        if len(self.players) >= MAX_PLAYERS:
            raise GameError("Room is full")
        p = Player(
            id=uuid.uuid4().hex[:8],
            name=name.strip()[:16] or "Player",
            color=COLORS[len(self.players)],
            position_tile_id=self.start_tile,
        )
        self.players[p.id] = p
        return p

    def set_board(self, board: Board) -> None:
        """Swap the map while still in the lobby; everyone moves to the new Bank."""
        if self.phase != Phase.LOBBY:
            raise GameError("Game already started")
        self.board = board
        self.start_tile = next(t.id for t in board.tiles.values() if t.type == TileType.BANK)
        for p in self.players.values():
            p.position_tile_id, p.previous_tile_id = self.start_tile, None

    def start(self, target_worth: int | None = None) -> None:
        if self.phase != Phase.LOBBY:
            raise GameError("Game already started")
        if not self.players:
            raise GameError("Need at least one player")
        if isinstance(target_worth, int) and not isinstance(target_worth, bool) and MIN_TARGET <= target_worth <= MAX_TARGET:
            self.target_worth = target_worth
        order = list(self.players.values())
        self.rng.shuffle(order)  # turn order is drawn at random
        self.players = {p.id: p for p in order}
        self.phase = Phase.AWAITING_ROLL
        self.say("Turn order: " + ", ".join(p.name for p in order))

    # --- walking ---

    def roll(self, player_id: str) -> int:
        self._require(Phase.AWAITING_ROLL, player_id)
        p = self.active
        n = self.rng.randint(1, MAX_ROLL)
        self.steps_left = n
        self.path, self.gains = [p.position_tile_id], [None]
        self.path_start_prev = p.previous_tile_id
        self.phase = Phase.MOVING
        self.events.append(("DICE_ROLLED", {"player_id": p.id, "value": n}))
        return n

    def step(self, player_id: str, tile_id: str) -> None:
        """One D-pad press: move forward one tile, or undo if it points back along this turn's path."""
        self._require(Phase.MOVING, player_id)
        if tile_id in self.options():
            self._advance_to(tile_id)
        elif tile_id == self.back_tile():
            self.undo(player_id)
        else:
            raise GameError("Can't go that way")

    def _advance_to(self, tile_id: str) -> None:
        p, tile = self.active, self.board.tiles[tile_id]
        p.previous_tile_id, p.position_tile_id = p.position_tile_id, tile_id
        self.steps_left -= 1
        gained = tile.suit if tile.type == TileType.SUIT and tile.suit not in p.suits else None
        if gained:
            p.suits.append(gained)
            self.events.append(("SUIT_GAINED", {"player_id": p.id, "suit": gained, "tile_id": tile_id}))
        self.path.append(tile_id)
        self.gains.append(gained)
        if tile.type == TileType.BANK:
            self._arrive_at_bank()
        elif not self.steps_left:
            self.phase = Phase.CONFIRM_LANDING

    def undo(self, player_id: str) -> None:
        if self.active is None or self.active.id != player_id:
            raise GameError("Not your turn")
        if self.phase not in (Phase.MOVING, Phase.CONFIRM_LANDING):
            raise GameError("Can't do that right now")
        if not self.back_tile():
            raise GameError("Already back at the start")
        p = self.active
        self.path.pop()
        if gained := self.gains.pop():
            p.suits.remove(gained)
        p.position_tile_id = self.path[-1]
        p.previous_tile_id = self.path[-2] if len(self.path) > 1 else self.path_start_prev
        self.steps_left += 1
        self.phase = Phase.MOVING

    def options(self) -> list[str]:
        """Forward moves: anywhere but back, unless it's a dead end. Leaving the Bank, any direction is fine."""
        p = self.active
        here = self.board.tiles[p.position_tile_id]
        if here.type == TileType.BANK and len(self.path) <= 1:
            return list(here.neighbors)
        return [n for n in here.neighbors if n != p.previous_tile_id] or here.neighbors

    def back_tile(self) -> str | None:
        return self.path[-2] if len(self.path) > 1 else None

    def move_dirs(self) -> dict[str, str]:
        """D-pad button -> square, for every move from here (forward options plus the step back).
        Tries every way of giving the roads distinct buttons and keeps the one that (1) preserves the roads'
        clockwise order around the square, so the buttons go round in the same order as the roads, then
        (2) has the smallest worst-case angle between a road and its button, then (3) the smallest total.
        Boards have at most 4 roads per square, so there are at most 24 candidates."""
        here = self.board.tiles[self.active.position_tile_id]
        ways = list(dict.fromkeys(self.options() + ([self.back_tile()] if self.back_tile() else [])))
        angle = {t: math.atan2(self.board.tiles[t].y - here.y, self.board.tiles[t].x - here.x) for t in ways}
        ways.sort(key=lambda t: angle[t])  # clockwise on screen (y grows down)
        buttons = ["up", "right", "down", "left"]  # also clockwise

        def off(t, b):
            return abs((angle[t] - DPAD[b] + math.pi) % (2 * math.pi) - math.pi)

        def keeps_order(pick):
            idx = [buttons.index(b) for b in pick]
            return len(idx) < 3 or sum((idx[(i + 1) % len(idx)] - idx[i]) % 4 for i in range(len(idx))) == 4

        best = min((p for p in itertools.permutations(buttons, len(ways))),
                   key=lambda p: (not keeps_order(p), max(off(t, b) for t, b in zip(ways, p)),
                                  sum(off(t, b) for t, b in zip(ways, p)), p))
        return dict(zip(best, ways))

    # --- the Bank: promotion, win check, stock market ---

    def _arrive_at_bank(self) -> None:
        p = self.active
        missing = len(ALL_SUITS - set(p.suits))
        self.reward = None
        if missing <= p.wild_suits:
            p.wild_suits -= missing
            before = p.level
            p.level += 1
            p.suits = []
            pay = salary(self.board, p, before)
            self.give(p, pay)
            self.reward = {"level": p.level, "base": BASE_SALARY, "promotion": 150 * before,
                           "shop_bonus": pay - BASE_SALARY - 150 * before, "total": pay, "wilds_used": missing}
            self.events.append(("LEVEL_UP", {"player_id": p.id, "level": p.level, "salary": pay}))
            self.say(f"{p.name} was promoted to level {p.level} and earned {pay}G!")
        if net_worth(self.board, p) >= self.target_worth:
            self._game_over(p, f"{p.name} reached {self.target_worth}G and made it to the Bank!")
            return
        # Visiting the Bank commits the walk so far: stock trades and salary can't be undone.
        self.path, self.gains, self.path_start_prev = [p.position_tile_id], [None], p.previous_tile_id
        self.trade_at_bank = True
        self.phase = Phase.BANK_REWARD if self.reward else Phase.TRADE_STOCKS

    def warp_to_bank(self) -> str:
        p = self.active
        p.position_tile_id, p.previous_tile_id = self.start_tile, None
        self.steps_left = 0
        self._arrive_at_bank()
        return "handled"

    def open_stocks(self, player_id: str) -> None:
        """Before rolling you may sell (not buy) stocks."""
        self._require(Phase.AWAITING_ROLL, player_id)
        if not any(self.active.stocks.values()):
            raise GameError("You don't own any stocks")
        self.trade_at_bank = False
        self.phase = Phase.TRADE_STOCKS

    def trade_stock(self, player_id: str, district_id: str, delta: int) -> None:
        self._require(Phase.TRADE_STOCKS, player_id)
        d = self.board.districts.get(district_id)
        if d is None or not isinstance(delta, int) or isinstance(delta, bool) or delta == 0:
            raise GameError("Invalid trade")
        if abs(delta) > MAX_SHARES_PER_TRADE:
            raise GameError(f"At most {MAX_SHARES_PER_TRADE} shares per trade")
        p, owned = self.active, self.active.stocks.get(district_id, 0)
        cost = delta * d.stock_price
        if delta > 0 and not self.trade_at_bank:
            raise GameError("Stocks can only be bought at the Bank")
        if cost > p.cash:
            raise GameError("Not enough cash")
        if -delta > owned:
            raise GameError("You don't own that many shares")
        self.take(p, cost) if cost > 0 else self.give(p, -cost)
        self.add_shares(p, district_id, delta)
        self.events.append(("STOCK_TRADED", {"player_id": p.id, "district_id": district_id, "delta": delta}))
        self.say(f"{p.name} {'bought' if delta > 0 else 'sold'} {abs(delta)} {d.name} shares")

    # --- landing ---

    def confirm_landing(self, player_id: str) -> None:
        self._require(Phase.CONFIRM_LANDING, player_id)
        self.path, self.gains = [], []
        p, tile, shop = self.active, self.landed_tile(), self.landed_shop()
        if shop:
            self.events.append(("LANDED", {"player_id": p.id, "shop_id": shop.id}))  # TV shows the shop's info card
        if tile.type == TileType.ROLL_AGAIN:
            self.say(f"{p.name} gets to roll again!")
            self.phase = Phase.AWAITING_ROLL
        elif tile.type in (TileType.CHANCE, TileType.SUIT):
            self.phase = Phase.VENTURE  # suit squares also draw a card when you land on them
        elif tile.type == TileType.ARCADE:
            self.arcade_result = None
            self.phase = Phase.ARCADE
        elif tile.type == TileType.STOCKBROKER:
            self.trade_at_bank, self.steps_left = True, 0  # buying allowed; closing the market ends the turn
            self.phase = Phase.TRADE_STOCKS
        elif tile.type == TileType.TAKE_A_BREAK:
            p.on_break = True
            self.say(f"{p.name} takes a break: their shops charge no rent until their next turn")
            self._finish_turn()
        elif tile.type == TileType.BOON:
            p.boon = True
            self.say(f"Boon! {p.name} earns {int(BOON_RATE * 100)}% of all rent paid until their next turn")
            self._finish_turn()
        elif shop is None:
            self.say(f"{p.name} landed on {tile.type.value.replace('_', ' ')}")
            self._finish_turn()
        elif shop.owner_id is None:
            # buying is allowed if cash + stocks cover it; any shortfall becomes debt to sell off
            if p.cash + stock_value(self.board, p) >= shop.current_value:
                self.phase = Phase.BUY_SHOP
            else:
                self.say(f"{p.name} can't afford {shop.name}")
                self._finish_turn()
        elif shop.owner_id == p.id:
            if self.invest_options():
                self.phase = Phase.INVEST
            else:
                self._finish_turn()
        else:
            self._pay_rent(p, shop)
            if p.cash >= BUYOUT_FACTOR * shop.current_value:
                self.phase = Phase.BUYOUT
            else:
                self._finish_turn()

    def rent(self, shop: Shop) -> int:
        """Current rent, counting Take-a-Break (closed shops charge nothing)."""
        return 0 if self.players[shop.owner_id].on_break else toll(self.board, shop)

    def _pay_rent(self, p: Player, shop: Shop) -> None:
        owner, fee = self.players[shop.owner_id], self.rent(shop)
        if not fee:
            self.say(f"{shop.name} is closed while {owner.name} takes a break: no rent")
            return
        self.take(p, fee)
        self.give(owner, fee)
        self.events.append(("TOLL_PAID", {"shop_id": shop.id, "amount": fee, "payer_id": p.id, "owner_id": owner.id}))
        self.say(f"{p.name} paid {fee}G rent to {owner.name}!")
        for holder in self.players.values():
            if (shares := holder.stocks.get(shop.district_id, 0)) and (div := dividend(fee, shares)):
                self.give(holder, div)
                self.say(f"{holder.name} earned a {div}G dividend")
        for q in self.players.values():
            if q.boon and q.id != p.id and (cut := int(fee * BOON_RATE)):
                self.give(q, cut)  # the Bank pays the commission
                self.say(f"{q.name}'s Boon: +{cut}G")

    def buy_shop(self, player_id: str) -> None:
        self._require(Phase.BUY_SHOP, player_id)
        p, shop = self.active, self.landed_shop()
        self.take(p, shop.current_value)
        shop.owner_id = p.id
        self.events.append(("SHOP_BOUGHT", {"shop_id": shop.id, "player_id": p.id, "price": shop.current_value}))
        self.say(f"{p.name} bought {shop.name} for {shop.current_value}G!")
        self._finish_turn()

    def buyout(self, player_id: str) -> None:
        """Force-buy the rival shop you just landed on for 5x its value, paid to its owner."""
        self._require(Phase.BUYOUT, player_id)
        p, shop = self.active, self.landed_shop()
        owner, price = self.players[shop.owner_id], BUYOUT_FACTOR * shop.current_value
        self.take(p, price)
        self.give(owner, price)
        shop.owner_id = p.id
        self.events.append(("SHOP_BOUGHT", {"shop_id": shop.id, "player_id": p.id, "price": price}))
        self.say(f"{p.name} bought out {shop.name} from {owner.name} for {price}G!")
        self._finish_turn()

    def invest(self, player_id: str, shop_id: str, amount: int) -> None:
        """Put capital into one of your shops in the district you landed in."""
        self._require(Phase.INVEST, player_id)
        room = self.invest_options().get(shop_id)
        if room is None or not isinstance(amount, int) or isinstance(amount, bool) or not 0 < amount <= room:
            raise GameError("Can't invest that")
        p, shop = self.active, self.board.shops[shop_id]
        self.take(p, amount)
        shop.current_value += amount
        refresh_stock_prices(self.board)
        self.events.append(("INVESTED", {"shop_id": shop_id, "player_id": p.id, "amount": amount}))
        self.say(f"{p.name} invested {amount}G in {shop.name}!")
        self._finish_turn()

    def invest_options(self) -> dict[str, int]:
        """shop_id -> how much more it can take, for the active player's shops in the landed district."""
        p, landed = self.active, self.landed_shop()
        return {
            s.id: room for s in self.board.shops.values()
            if s.owner_id == p.id and s.district_id == landed.district_id
            and (room := invest_room(self.board, s, p.cash)) > 0
        }

    # --- venture grid + cards ---

    def pick_venture(self, player_id: str, index: int) -> None:
        self._require(Phase.VENTURE, player_id)
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(self.venture_grid) \
                or self.venture_grid[index] is not None:
            raise GameError("Pick an empty panel")
        p = self.active
        self.venture_grid[index] = p.id
        bonus = line_bonus(self.venture_grid, index)
        if bonus:
            self.give(p, bonus)
            self.say(f"{p.name} lined up panels for {bonus}G!")
        if all(self.venture_grid):
            self.venture_grid = [None] * GRID_SIZE ** 2
        self.card = self.rng.choice(DECK)
        self.events.append(("VENTURE_PICKED", {"player_id": p.id, "index": index, "bonus": bonus, "card": self.card.text}))
        self.phase = Phase.VENTURE_CARD

    def resolve_card(self, player_id: str, accept: bool) -> None:
        self._require(Phase.VENTURE_CARD, player_id)
        card, p = self.card, self.active
        if card.optional and not accept:
            self.say(f"{p.name} passed on the card")
            return self._finish_turn()
        outcome = card.effect(self, p)
        self.say(f"{p.name}: {card.text}")
        if outcome == "roll":
            self.phase = Phase.AWAITING_ROLL
        elif outcome != "handled":
            self._finish_turn()

    # --- arcade: Lucky Slots ---

    def spin_arcade(self, player_id: str) -> None:
        self._require(Phase.ARCADE, player_id)
        if self.arcade_result:
            raise GameError("Already spun")
        p = self.active
        symbol = self.rng.choices([s for _, s in SLOTS], weights=[w for w, _ in SLOTS])[0]
        if symbol:
            reels = [symbol] * 3
        else:  # a losing spin never shows three of a kind
            reels = self.rng.sample(REEL_SYMBOLS, 3)
        prize = "No match. Better luck next time!"
        if symbol == "seven":
            self.give(p, 500 * p.level)
            prize = f"Triple 7! +{500 * p.level}G"
        elif symbol == "coin":
            self.give(p, 50 * p.level)
            prize = f"Coins! +{50 * p.level}G"
        elif symbol == "star":
            p.wild_suits = min(MAX_WILD_SUITS, p.wild_suits + 1)
            prize = "Stars! A wild suit card"
        elif symbol == "chart":
            d = self.rng.choice(sorted(self.board.districts))
            self.add_shares(p, d, 5)
            prize = f"Charts! 5 {self.board.districts[d].name} shares"
        self.arcade_result = {"reels": reels, "prize": prize}
        self.events.append(("ARCADE_RESULT", {"player_id": p.id, **self.arcade_result}))
        self.say(f"{p.name} at the arcade: {prize}")

    # --- debt + bankruptcy ---

    def debt_items(self) -> list[dict]:
        p = self.active
        items = [{"kind": "shop", "id": s.id, "label": s.name, "value": int(s.current_value * DEBT_SALE_RATE)}
                 for s in self.board.shops.values() if s.owner_id == p.id]
        for d_id, qty in p.stocks.items():
            d = self.board.districts[d_id]
            sell = min(qty, -(p.cash // d.stock_price))  # just enough shares to clear the debt
            items.append({"kind": "stock", "id": d_id, "label": f"{sell} {d.name} shares", "value": sell * d.stock_price})
        return items

    def debt_sell(self, player_id: str, kind: str, item_id: str) -> None:
        self._require(Phase.DEBT, player_id)
        item = next((i for i in self.debt_items() if i["kind"] == kind and i["id"] == item_id), None)
        if item is None:
            raise GameError("Nothing to sell there")
        p = self.active
        if kind == "shop":
            shop = self.board.shops[item_id]
            shop.owner_id = None
            shop.current_value = shop.base_value  # back on the market at its original price
            refresh_stock_prices(self.board)
        else:
            d = self.board.districts[item_id]
            self.add_shares(p, item_id, -(item["value"] // d.stock_price))
        self.give(p, item["value"])
        self.say(f"{p.name} sold {item['label']} for {item['value']}G")
        self._finish_turn()

    def _finish_turn(self) -> None:
        """End the turn, unless the player is in debt: then they must sell first (or go bankrupt)."""
        p = self.active
        if p.cash >= 0:
            return self._end_turn()
        if net_worth(self.board, p) <= 0 or not self.debt_items():
            p.bankrupt = True
            self.events.append(("BANKRUPT", {"player_id": p.id}))
            winner = self.standings()[-1]
            self._game_over(winner, f"{p.name} went bankrupt! {winner.name} has the highest net worth.")
            return
        self.phase = Phase.DEBT

    def _game_over(self, winner: Player, message: str) -> None:
        self.phase, self.winner_id = Phase.GAME_OVER, winner.id
        self.events.append(("GAME_OVER", {"winner_id": winner.id}))
        self.say(message)

    # --- popups: Ⓑ closes whichever one is open ---

    def dismiss(self, player_id: str) -> None:
        if self.active is None or self.active.id != player_id:
            raise GameError("Not your turn")
        match self.phase:
            case Phase.BUY_SHOP | Phase.BUYOUT | Phase.INVEST:
                self._finish_turn()
            case Phase.BANK_REWARD:
                self.phase = Phase.TRADE_STOCKS
            case Phase.TRADE_STOCKS:
                if not self.trade_at_bank:
                    self.phase = Phase.AWAITING_ROLL
                elif self.steps_left:
                    self.phase = Phase.MOVING
                else:
                    self._finish_turn()  # landed exactly on the Bank
            case Phase.VENTURE_CARD:
                self.resolve_card(player_id, accept=False)
            case Phase.ARCADE:
                self._finish_turn()
            case _:
                raise GameError("Nothing to close")

    def landed_tile(self) -> Tile:
        return self.board.tiles[self.active.position_tile_id]

    def landed_shop(self) -> Shop | None:
        return self.board.shops.get(self.landed_tile().shop_id)

    def _end_turn(self) -> None:
        self.phase = Phase.AWAITING_ROLL
        self.turn = (self.turn + 1) % len(self.players)
        self.active.on_break = self.active.boon = False  # both last "until the start of your next turn"

    def _require(self, phase: Phase, player_id: str) -> None:
        if self.active is None or self.active.id != player_id:
            raise GameError("Not your turn")
        if self.phase != phase:
            raise GameError("Can't do that right now")

    # --- what clients see ---

    def prompt(self) -> dict | None:
        """What the active player's phone (and the TV popup) should show right now."""
        match self.phase:
            case Phase.AWAITING_ROLL:
                return {"prompt_type": "ROLL", "can_sell": any(self.active.stocks.values())}
            case Phase.MOVING:
                return {"prompt_type": "MOVE", "options": self.options(), "back": self.back_tile(),
                        "dirs": self.move_dirs(), "steps_left": self.steps_left}
            case Phase.CONFIRM_LANDING:
                return {"prompt_type": "CONFIRM_LANDING", "tile_id": self.active.position_tile_id}
            case Phase.BUY_SHOP:
                return {"prompt_type": "BUY_SHOP", "shop_id": self.landed_shop().id}
            case Phase.BUYOUT:
                shop = self.landed_shop()
                return {"prompt_type": "BUYOUT", "shop_id": shop.id, "price": BUYOUT_FACTOR * shop.current_value}
            case Phase.INVEST:
                return {"prompt_type": "INVEST", "shops": self.invest_options()}
            case Phase.TRADE_STOCKS:
                return {"prompt_type": "STOCKS", "at_bank": self.trade_at_bank, "steps_left": self.steps_left}
            case Phase.BANK_REWARD:
                return {"prompt_type": "BANK_REWARD", **self.reward}
            case Phase.VENTURE:
                return {"prompt_type": "VENTURE"}
            case Phase.VENTURE_CARD:
                return {"prompt_type": "VENTURE_CARD", "text": self.card.text, "optional": self.card.optional}
            case Phase.ARCADE:
                return {"prompt_type": "ARCADE", "result": self.arcade_result}
            case Phase.DEBT:
                return {"prompt_type": "DEBT", "debt": -self.active.cash, "items": self.debt_items()}
        return None

    def state(self) -> dict:
        return {
            "phase": self.phase,
            "turn_player_id": self.active.id if self.active else None,
            "steps_left": self.steps_left,
            "options": self.options() if self.phase == Phase.MOVING else [],
            "move_dirs": self.move_dirs() if self.phase == Phase.MOVING else {},  # TV draws these as arrows
            "path": self.path,
            "prompt": self.prompt() if self.active else None,
            "venture_grid": self.venture_grid,
            "target_worth": self.target_worth,
            "winner_id": self.winner_id,
            "players": [{**p.model_dump(), "net_worth": net_worth(self.board, p)} for p in self.players.values()],
            "tolls": {s.id: self.rent(s) for s in self.board.shops.values() if s.owner_id},
            "max_values": {s.id: max_value(self.board, s) for s in self.board.shops.values() if s.owner_id},
            "board": self.board.model_dump(),
        }
