# Project Specification: Python Jackbox-Style Board Game (*Fortune Street* Clone)

## 1. Overview
A local-multiplayer, turn-based economic board game inspired by Wii's *Fortune Street* (*Itadaki Street*). Up to 4 players connect via their mobile phone browsers to a shared host screen (TV/monitor) powered by a local Python web server.

### Core Gameplay Loop
Players traverse a graph-based board, collecting four suits (Spade, Heart, Diamond, Club) to level up at the Bank, buying and investing in shops grouped into districts, and trading district stocks to manipulate net worth. First player to reach the target net worth and return to the Bank wins.

---

## 2. Tech Stack
* **Backend & Game Engine:** Python 3.11+, FastAPI, Uvicorn, Pydantic
* **Real-Time Transport:** Native FastAPI WebSockets
* **Host Display (`/host`):** HTML5, CSS3, SVG or HTML5 Canvas, Vanilla JS
* **Mobile Controller (`/play`):** HTML5, CSS3, Vanilla JS (mobile-first responsive UI)
* **Persistence:** In-memory state (optional SQLite/JSON dump for match recovery)

---

## 3. System Architecture

```text
+-------------------+         WebSocket (JSON)         +-----------------------+

|   Host Screen     | <------------------------------> |                       |
|  (TV / Monitor)   |   Broadcasts full board state    |   Python Game Server  |
+-------------------+                                  |   (FastAPI + Async)   |

                                                       |                       |
+-------------------+         WebSocket (JSON)         |  - Game State Machine |

|  Player Phones    | <------------------------------> |  - Graph Board Engine |
|  (1 to 4 Clients) |   Sends inputs / Receives menus  |  - Stock & Shop Math  |
+-------------------+                                  +-----------------------+
```

### Client Roles
1. **Host Client (`/host`):** Passive display. Renders the board graph, animated player tokens, shop ownership/levels, district stock ticker, and turn announcements.
2. **Controller Client (`/play`):** Active input. Displays room code login, player cash/net worth, private stock portfolio, and context-sensitive action buttons (Roll, Choose Direction, Buy/Invest, Buy/Sell Stock).

---

## 4. Data Models (Pydantic / Python)

### 4.1 Board & Tiles (Directed Graph)
Unlike linear boards, intersections require a graph structure where tiles link to valid next nodes.

```python
from enum import Enum
from pydantic import BaseModel
from typing import Optional

class TileType(str, Enum):
    BANK = "bank"
    SHOP = "shop"
    SUIT = "suit"           # Spade, Heart, Diamond, Club
    CHANCE = "chance"       # Venture cards / random events
    ARCADE = "arcade"       # Mini-games / bonus cash
    WARP = "warp"           # Teleports to linked tile

class Tile(BaseModel):
    id: str
    x: float                # Normalized coordinates (0.0 - 1.0) for Host rendering
    y: float
    type: TileType
    neighbors: list[str]    # List of adjacent tile IDs
    district_id: Optional[str] = None
    suit: Optional[str] = None
    shop_id: Optional[str] = None
```

### 4.2 Economy: Shops, Districts & Stocks

```python
class Shop(BaseModel):
    id: str
    name: str
    district_id: str
    base_value: int
    base_price: int
    current_value: int
    max_capital: int
    owner_id: Optional[str] = None
    rank: int = 1           # Visual tier (1 to 5 stars)

class District(BaseModel):
    id: str
    name: str
    color: str
    shop_ids: list[str]
    stock_price: int = 10   # Recalculated dynamically on shop upgrades/trades
```

### 4.3 Player State

```python
class Player(BaseModel):
    id: str
    name: str
    color: str
    is_bot: bool = False
    connected: bool = True
    cash: int = 1500
    position_tile_id: str
    previous_tile_id: Optional[str] = None  # Prevents immediate U-turns unless forced
    level: int = 1
    suits: set[str] = set()                 # {"spade", "heart", "diamond", "club"}
    stocks: dict[str, int] = {}             # {district_id: share_count}

    def net_worth(self, shops: dict[str, Shop], districts: dict[str, District]) -> int:
        shop_val = sum(s.current_value for s in shops.values() if s.owner_id == self.id)
        stock_val = sum(qty * districts[d_id].stock_price for d_id, qty in self.stocks.items())
        return self.cash + shop_val + stock_val
```

---

## 5. Turn State Machine

The game engine enforces a strict finite state machine per room to prevent out-of-order WebSocket messages.

```text
[LOBBY] 
   │ (Host starts game)
   ▼
[TURN_START] ──► (Optional: Sell Stocks / Propose Trade)
   │
   ▼
[AWAITING_ROLL] ──► Player rolls die (1 to max_roll)
   │
   ▼
[MOVING_STEP] ◄───┐ (Decrements remaining steps by 1)
   │              │
   ├─► At Intersection? ──► [CHOOSE_DIRECTION] ──┘
   ├─► Passing Bank?    ──► [BANK_PASS_PROMPT] (Level up if 4 suits + Buy Stock) ──┘
   └─► Steps == 0?      ──► [LANDED_ACTION]
                               │
                               ├─► Unowned Shop: Prompt Buy
                               ├─► Enemy Shop:   Deduct Toll -> Owner
                               ├─► Own Shop:     Prompt Invest Capital
                               ├─► Suit Tile:    Grant Suit
                               └─► Chance Tile:  Trigger Venture Event
   │
   ▼
[CHECK_WIN_CONDITION] ──► (Net Worth >= Target AND at Bank?) ──► [GAME_OVER]
   │ (False)
   ▼
(Next Player -> [TURN_START])
```

---

## 6. Economy Formulas (Core Mechanics)

To capture the strategic feel of *Fortune Street*, implement these baseline formulas:

* **District Monopoly Multiplier:**
  * 1 shop owned in district: `1.0x` base price
  * 2 shops owned in district: `1.5x` base price
  * 3+ shops owned in district: `2.0x` base price
* **Shop Toll Calculation:**
  \[\text{Toll} = \lfloor \text{Current Value} \times 0.20 \times \text{Monopoly Multiplier} \rfloor\]
* **Stock Price Calculation:**
  \[\text{Stock Price} = \max\left(5, \left\lfloor \frac{\sum \text{District Shop Values}}{10 \times \text{Number of Shops in District}} \right\rfloor + \text{Market Drift}\right)\]
  *(Buying 10+ shares in one turn increases `Market Drift` by +1; selling 10+ decreases by -1).*
* **Level-Up Bonus (at Bank with 4 suits):**
  \[\text{Salary} = 200 + (100 \times \text{New Level}) + \lfloor 0.10 \times \text{Total Owned Shop Value} \rfloor\]

---

## 7. WebSocket Protocol

All messages follow a strict envelope: `{"event": "<EVENT_NAME>", "payload": {...}}`.

### Client -> Server Events

| Event | Sender | Payload Example | Description |
| :--- | :--- | :--- | :--- |
| `JOIN_ROOM` | Phone | `{"room_code": "ABCD", "name": "Alex"}` | Registers player in lobby. |
| `START_GAME` | Host | `{"board_id": "classic_loop", "target_worth": 15000}` | Transitions `LOBBY` -> `TURN_START`. |
| `ROLL_DICE` | Phone | `{}` | Triggers RNG roll on server. |
| `SELECT_TILE` | Phone | `{"tile_id": "tile_14"}` | Resolves fork in the road. |
| `BUY_SHOP` | Phone | `{"confirm": true}` | Purchases unowned shop. |
| `INVEST_SHOP` | Phone | `{"shop_id": "s_04", "amount": 250}` | Upgrades owned shop value. |
| `TRADE_STOCK` | Phone | `{"district_id": "d_red", "delta": 10}` | `+` to buy (at Bank), `-` to sell. |

### Server -> Client Events

| Event | Target | Payload Example | Description |
| :--- | :--- | :--- | :--- |
| `STATE_SYNC` | Host | `{full_game_state_json}` | Updates board, positions, and ticker. |
| `PLAYER_PROMPT` | Phone | `{"prompt_type": "CHOOSE_DIR", "options": ["t_5", "t_9"]}` | Renders dynamic controls on active phone. |
| `TOAST_ALERT` | All | `{"message": "Alex paid 420G toll to Sam!"}` | Triggers banner notification on TV. |

---

## 8. Suggested Directory Structure

```text
fortune-party/
├── server/
│   ├── main.py              # FastAPI app, static file serving, WebSocket endpoint
│   ├── room_manager.py      # Room creation, 4-char codes, connection registry
│   ├── engine.py            # Turn state machine & movement resolver
│   ├── economy.py           # Shop pricing, tolls, stock market math
│   ├── bot_ai.py            # Simple heuristic AI for empty player slots
│   └── models.py            # Pydantic schemas
├── boards/
│   └── slimes_castle.json   # Board layout graph, tile coordinates, districts
├── static/
│   ├── host/
│   │   ├── index.html       # TV screen layout
│   │   ├── board.js         # Canvas/SVG graph renderer & token animations
│   │   └── host.css
│   └── play/
│       ├── index.html       # Mobile controller layout
│       ├── controller.js    # Dynamic button/menu renderer
│       └── play.css
└── requirements.txt         # fastapi, uvicorn[standard], pydantic
```

---

## 9. Development Milestones
1. **Milestone 1 (Core Loop):** Room code lobby, 4-player connection, dice roll, and graph movement without intersections.
2. **Milestone 2 (Board Graph & UI):** JSON board loader, intersection branching prompts on phone, SVG/Canvas rendering on Host.
3. **Milestone 3 (Shops & Districts):** Buying shops, calculating tolls, capital investments, and monopoly multipliers.
4. **Milestone 4 (Stocks & Suits):** Suit collection, Bank salary/level-up loop, private phone stock-buying UI, and dynamic stock price shifts.
5. **Milestone 5 (Polish & Bots):** Venture cards (`CHANCE` tiles), and sound effects on Host.
