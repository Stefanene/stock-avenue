from enum import Enum
from typing import Optional

from pydantic import BaseModel


class TileType(str, Enum):
    BANK = "bank"
    SHOP = "shop"
    SUIT = "suit"
    CHANCE = "chance"
    ARCADE = "arcade"
    WARP = "warp"
    ROLL_AGAIN = "roll_again"      # landing here gives the same player another roll
    STOCKBROKER = "stockbroker"    # landing here opens the stock market (buying allowed)
    TAKE_A_BREAK = "take_a_break"  # landing here closes your shops (no rent) until your next turn
    BOON = "boon"                  # landing here earns you 20% of all rent others pay until your next turn


class Tile(BaseModel):
    id: str
    x: float  # normalized 0.0-1.0 for host rendering
    y: float
    type: TileType
    neighbors: list[str]
    district_id: Optional[str] = None
    suit: Optional[str] = None
    shop_id: Optional[str] = None


class Shop(BaseModel):
    id: str
    name: str
    district_id: str
    base_value: int
    current_value: int
    owner_id: Optional[str] = None


class District(BaseModel):
    id: str
    name: str
    color: str
    shop_ids: list[str]
    stock_price: int = 10
    drift: int = 0  # nudged by big trades, added on top of the value-based price


class Board(BaseModel):
    name: str
    tiles: dict[str, Tile]
    shops: dict[str, Shop]
    districts: dict[str, District]


class Phase(str, Enum):
    LOBBY = "lobby"
    AWAITING_ROLL = "awaiting_roll"
    MOVING = "moving"
    CONFIRM_LANDING = "confirm_landing"
    BUY_SHOP = "buy_shop"
    INVEST = "invest"
    TRADE_STOCKS = "trade_stocks"
    BANK_REWARD = "bank_reward"    # promotion popup
    BUYOUT = "buyout"              # offer to force-buy the rival shop you just paid rent at
    DEBT = "debt"                  # cash < 0: must sell until it isn't
    VENTURE = "venture"            # pick a panel on the 8x8 grid
    VENTURE_CARD = "venture_card"  # the drawn card is shown
    ARCADE = "arcade"              # slot machine: spin, then see the result
    GAME_OVER = "game_over"


class Player(BaseModel):
    id: str
    name: str
    color: str
    connected: bool = True
    cash: int = 1500
    position_tile_id: str
    previous_tile_id: Optional[str] = None
    level: int = 1
    suits: list[str] = []          # collected this lap: spade/heart/diamond/club
    stocks: dict[str, int] = {}    # district_id -> shares
    wild_suits: int = 0            # stand in for any missing suit at the Bank
    bankrupt: bool = False
    on_break: bool = False         # Take-a-Break: shops closed until this player's next turn
    boon: bool = False             # Boon: earning a cut of everyone's rent until this player's next turn
