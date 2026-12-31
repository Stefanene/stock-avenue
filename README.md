# Stock Avenue

A local multiplayer board game about money, played from your couch. One screen (a TV or laptop) shows the board, and up to 4 players join and play from their phone browsers. You don't need to install an app.

Players move around a board, buy shops, collect suits to get promoted at the Bank, and trade district stocks. The first player to reach the target net worth and get back to the Bank wins. If someone goes bankrupt first, the richest player wins. The design is in [SPEC.md](SPEC.md), and the rules it follows are in [RULES.md](RULES.md). See [Rules coverage](#rules-coverage) for what's implemented.

## Run it

You need Python 3.11+.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m server.main
```

The server prints two URLs that use your computer's LAN address:

- **TV / host:** open `http://<your-ip>:8000/host`. It creates a room, and the sidebar's start menu shows the 4-letter code, the join link, and a **map picker**. Picking a map previews the whole board. After **Start game**, the menu folds away and the code stays as small text at the top left. Sound turns on once you click **Start game** (browsers need a click before they'll play audio), and there's a mute button in the sidebar.
- **Phones:** open `http://<your-ip>:8000/play` and enter the code and a name.

Phones need to be on the same Wi-Fi as the computer. If they can't connect, check whether your OS firewall is blocking incoming connections to Python.

For solo testing, open `/host` in one browser tab and `/play` in a few more. In a desktop browser, the arrow keys work as the D-pad, **Enter**/**Z** is Ⓐ, and **Backspace**/**X** is Ⓑ. If a phone sleeps or reloads, it rejoins as the same player automatically.

## How to play

Each phone is a gamepad with a D-pad, **Ⓐ** (select) and **Ⓑ** (back). It dims when it isn't your move.

1. **Start:** the host picks a map and presses **Start game**, and turn order is drawn at random.
2. **Roll:** on your turn press **Ⓐ**. Or, before rolling, press **Ⓑ** to sell stocks.
3. **Walk:** each D-pad press moves one tile.
   - Forward arrows light up white, and the TV pulses those tiles.
   - The light-blue arrow, or **Ⓑ**, steps back and returns that step.
   - You can't U-turn, except at a dead end or when leaving the Bank, where any direction is fine.
4. **Land:** when you run out of steps, choose **Ⓐ Land here** or **Ⓑ Go back**.
5. **Popups:** shop purchases, the stock market, promotions, Chance, the arcade and debt each open as a card in the middle of your phone. **Ⓑ closes it.** The TV shows the same card in the center of the board for everyone to watch.

**TV camera:** the board is shown at a 45° tilt, like a table seen at an angle, so it looks 3D. Tiles have a raised edge and tokens look like thick discs. The camera stays centered on whoever's turn it is and pans smoothly as they step. When a popup is open, the camera pans so the player stays visible above it. The view zooms out to the whole board in the lobby and at game over. A **minimap** in the bottom-left gives an overview of the whole board:
- shops in their owner's color, or white with the district border if unowned
- special squares as symbols (🏦 ? ★ 🎲 ♠ ♥ ♦ ♣)

**Shops on the TV:**
- Unowned shops show their price.
- Owned shops are filled with the owner's color and show a small building and **only their rent**. The building grows from 1 to 3 floors as the shop's value rises (at 1.3× and 2× its base).
- The Bank has its own building drawing.
- When someone lands on a shop, a small **info card** appears next to it for a few seconds:
  - its district and how many shops there the owner holds
  - rent, value, max value and stock price
  - or, while it's for sale: the price and the rent if bought

Amounts of gold appear with a small gold coin in place of the "G", on both the TV and the phones.

All of these are in `static/host/index.html`:
- `ZOOM_TILES` sets the zoom.
- `--tilt` sets the angle (`0deg` gives a flat top-down view).
- `perspective` on `#stage` sets how strong the depth effect is.

What each square does:

| Square | Effect |
| --- | --- |
| Unowned shop | Buy it at its value. Allowed if your cash plus stocks cover the price; any shortfall puts you in debt. |
| Rival's shop | You pay rent. If you then have 5× the shop's value in cash, you're offered a forced **buyout** for that amount, paid to the owner. |
| Your shop | Invest up to 999G this turn in any of your shops in that district (▲▼ pick, ◀▶ amount, Ⓐ invest). |
| ♠ ♥ ♦ ♣ suit | Collected when you pass or land. Landing also draws a Chance card. |
| ? Chance | Pick a panel on the 8×8 Chance grid (D-pad and Ⓐ), then draw a card. Some cards are optional (Ⓐ accept, Ⓑ decline). |
| ★ Arcade | **Lucky Slots.** Three 7s pay 500G × level; three coins pay 50G × level; three stars give a wild suit card; three charts give 5 free shares. |
| 🎲 Roll again | Roll again straight away. |
| 📈 Stockbroker | Opens the stock market, and buying is allowed. |
| ☕ Take-a-Break | Your shops charge no rent until your next turn. |
| ✨ Boon | You earn 20% of every rent payment made by other players until your next turn, paid by the Bank. |
| Bank | Passing or landing opens the stock market (buy or sell up to 99 shares per trade). With all four suits you're promoted first, and a reward card shows the salary. Reaching the Bank locks in your walk so far. |

**Chance grid:** claimed panels turn your color. Lining up 4 in a row (in any direction) pays 40G; 5 to 7 pay 10G per panel plus 50G; 8 pays 200G. The grid resets once all 64 panels are claimed.

**Debt:** if your cash is below 0 at the end of your turn, a debt popup makes you sell: stock (just enough shares to cover it) or shops (sold back to the Bank at 75%). If your net worth is 0 or less, or there's nothing left to sell, you go bankrupt. The game ends right away and the highest net worth wins.

## Economy rules

| Rule | Formula |
| --- | --- |
| Cash cap | 999,999G |
| Rent multiplier | owning 1 / 2 / 3+ shops in a district → ×1.0 / ×1.5 / ×2.0; owning **all** of them (domination) → ×3.0 |
| Rent | `floor(value × 0.20 × multiplier)` |
| Max capital | a shop's value can grow to `base × (1 + your shops in that district)`, plus `2 × base` with domination |
| Investing | at most 999G per turn |
| Forced buyout | 5× the shop's current value, paid to the owner |
| Stock price | `max(5, floor(sum of district shop values / (10 × shops in district)) + drift)` |
| Drift | buying 10+ shares in one trade gives the district +1 drift; selling 10+ gives −1 |
| Dividends | when anyone pays rent in a district, each stockholder there gets `rent × shares / 200` from the Bank |
| Salary | `250 + 150 × level before promotion + floor(shop value / 10)` |
| Wild suit cards | fill in missing suits when promoting; hold up to 9 |
| Net worth | cash + shop values + shares × stock price |
| Win | net worth ≥ target (default 10,000G, allowed range 6,000–999,000G) when you pass or land on the Bank |
| Rankings | sorted by net worth; on ties, whoever plays later ranks higher |

The math lives in `server/economy.py`, and the Chance deck and grid scoring are in `server/ventures.py`.

## Rules coverage

This compares [RULES.md](RULES.md) with what's implemented.

| Rule | Status |
| --- | --- |
| Cash cap, net worth, target win at the Bank, target range | ✅ |
| Debt: forced selling, shops sold to the Bank at 75%, bankruptcy | ✅ (limit of 1 bankruptcy, as in Tour mode) |
| Highest net worth wins after a bankruptcy; ties go to later turn order | ✅ |
| Random turn order | ✅ (a shuffle, with no number machines) |
| Choosing a path at forks and when leaving the Bank | ✅ |
| Suits, wild suit cards (max 9), promotion, salary formula | ✅ |
| Buying with cash + stocks backing, investing ≤ 999G/turn, Max Capital | ✅ (Max Capital factors are our own: the rules give no numbers) |
| Forced buyout at 5× | ✅ |
| Districts and domination | ✅ (×3.0 rent is our own number) |
| Stocks: ≤ 99 per trade, buy at the Bank, sell before rolling, 10+ drift, prices follow shop values | ✅ |
| Dividends | ✅ (rate is our own: 0.5% of rent per share) |
| Chance (venture) cards + 8×8 grid with line bonuses | ✅ with an original 18-card deck (RULES.md stops at card #2); the "1st/last place" tiebreak follows the rules |
| Suit squares draw a Chance card when you land on them | ✅ |
| Roll-on square | ✅ (the existing 🎲 tile; you press Ⓐ to roll) |
| Arcade | ✅ one original slot machine using the "Round the Blocks" prize table; warp prizes are skipped |
| Trades between players, auctions, selling shops to the Bank before rolling | ❌ not yet: these need a multi-phone negotiation UI |
| Vacant plots and their buildings (Checkpoint, Circus, Tax Office…) | ❌ not on this board |
| Stockbroker, Take-a-Break, Boon squares | ✅ (on Trefoil Park) |
| Boom, Change-of-Suit, Backstreet, Cannon, Switch squares | ❌ not on any board |
| The other three arcade minigames | ❌ |
| Easy Rules mode | ❌ only Standard Rules |
| Custom-mode bankruptcy limits (last player standing) | ❌ the game ends at the first bankruptcy |

## Tests

```sh
.venv/bin/python -m pytest
```

## Project layout

```
server/
  main.py          FastAPI app: page routes + the /ws WebSocket endpoint
  room_manager.py  Rooms, 4-letter codes, broadcasting to host + phones
  engine.py        Board loader + game rules: turn state machine, movement, landing, Bank, debt, arcade
  economy.py       Rent, multipliers, max capital, stock prices, dividends, salary, net worth
  ventures.py      Chance card deck and 8x8 grid line bonuses
  models.py        Pydantic models (Board, Tile, Shop, District, Player, Phase)
static/
  host/index.html  TV display: board, animations, center popups, sound
  play/index.html  Phone gamepad and popups
boards/
  lantern_bay.json       Figure-8 of two interlocking loops: 34 squares, Districts A–E
  trefoil_park.json      Three loops meeting at the Bank (3 roads out of it): 38 squares, Districts A–F
  bowtie_gardens.json    A circle with a triangle wing on each side: 38 squares, six 4-shop districts (A–F)
tests/             Engine rules + a WebSocket smoke test
```

## Board format

Boards live in `boards/<id>.json`:

```json
{
  "name": "Lantern Bay",
  "districts": [{"id": "d_red", "name": "Lantern Row", "color": "#e63946"}],
  "tiles": [
    {"id": "t17", "x": 0, "y": 2, "type": "bank"},
    {"id": "t18", "x": 0, "y": 1, "type": "shop", "district_id": "d_yellow", "name": "Flower Stand", "value": 100},
    {"id": "t01", "x": 0, "y": 0, "type": "chance"}
  ],
  "paths": [["t17", "t18", "t01"]]
}
```

- `x`/`y` are grid positions. The loader scales them to 0–1 and keeps the aspect ratio.
- Each entry in `paths` is a chain of tile IDs. Each step along a chain becomes a two-way link, so a tile with 3 or more links is a fork.
- Tile types: `bank` (exactly one), `shop`, `suit`, `chance`, `arcade`, `warp`, `roll_again`.
- The loader rejects a board that has no bank or more than one, a tile that isn't on any path, or a shop whose district isn't listed.
- Districts are named **District A**, **District B**, and so on.
- Any `boards/*.json` file shows up in the host's map picker. The server reads the list once at startup.
- The tests check every board: it must have all four suits, and there must be a legal lap from the Bank that passes all four and comes back. So a full lap can always earn a promotion.
- **Trefoil Park:** the Bank has three roads (up-left, up-right, down), and each ends at a Y-shaped fork. A curved road joins each pair of forks, giving three loops: top, bottom-left and bottom-right. Every loop passes the Bank, which is the top loop's bottom square.
  - The top loop has two 4-shop districts and 4 special squares.
  - Each bottom loop has two 5-shop districts and 4 special squares.
  - The forks (♣, ★ Arcade, 📈 Stockbroker) count as special squares of both loops they join.
  - Every district is a single run between special squares, and the Chance squares are at the far tip of each loop.
  - Suits carry over between Bank visits, so a promotion takes trips through different loops.
  - The tests check all of this.
- Coordinates can be decimals, not just whole grid steps. Trefoil Park's squares are spaced along curves.
- A square can have at most 4 roads, and the loader rejects boards with more, so the **D-pad is the only way to move**. The server gives each move (including the step back) its own button:
  - Buttons go round in the same clockwise order as the roads, so ▲▶▼◀ follow the roads around you.
  - Among those, it picks the assignment where the worst-fitting road is closest to its button's direction.
  - So diagonal or lopsided junctions still map predictably.
  - The phone and the TV use the same mapping.
- While you walk, the TV draws an **arrow along every road you can take**, on every step, not just at forks. Each arrow carries a badge with its D-pad button (▲▶▼◀), and the step back is light blue.
- Tile types also include `stockbroker`, `take_a_break`, `boon`.

## Protocol

Every message is JSON shaped like `{"event": "...", "payload": {...}}`.

| Direction | Event | Payload |
| --- | --- | --- |
| host → server | `CREATE_ROOM` | `{}` |
| host → server | `SELECT_BOARD` | `{board_id}`: lobby only; everyone moves to the new board's Bank |
| host → server | `START_GAME` | `{target_worth?}` (default 10000) |
| phone → server | `JOIN_ROOM` | `{room_code, name, player_id?}` (send `player_id` to rejoin) |
| phone → server | `ROLL_DICE` | `{}` |
| phone → server | `SELECT_TILE` | `{tile_id}`: one step; pointing back along this turn's path undoes |
| phone → server | `STEP_BACK` | `{}`: undo one step |
| phone → server | `CONFIRM_LANDING` | `{}`: end the walk here |
| phone → server | `BUY_SHOP` / `BUYOUT` | `{}` |
| phone → server | `INVEST_SHOP` | `{shop_id, amount}` |
| phone → server | `OPEN_STOCKS` | `{}`: open the sell-only market before rolling |
| phone → server | `TRADE_STOCK` | `{district_id, delta}` (`+` buys, at the Bank only; `−` sells; at most 99 shares either way) |
| phone → server | `VENTURE_PICK` | `{index}`: 0–63 on the Chance grid |
| phone → server | `VENTURE_ACCEPT` | `{}`: apply the drawn card |
| phone → server | `ARCADE_SPIN` | `{}` |
| phone → server | `DEBT_SELL` | `{kind: "shop" or "stock", id}` |
| phone → server | `DISMISS` | `{}`: Ⓑ on any popup (pass on a shop or buyout, skip investing, close the market or reward, decline an optional card, leave the arcade) |
| server → all | `STATE_SYNC` | full game state, including `board_id`, `boards` (id → name), `prompt` (the active player's open menu), `venture_grid`, each player's `net_worth`, and `tolls` |
| server → all | `TOAST_ALERT` | `{message}` |
| server → phone | `JOINED` | `{player_id, room_code}` |
| server → phone | `PLAYER_PROMPT` | `prompt_type` is one of `ROLL`, `MOVE`, `CONFIRM_LANDING`, `BUY_SHOP`, `BUYOUT`, `INVEST`, `STOCKS`, `BANK_REWARD`, `VENTURE`, `VENTURE_CARD`, `ARCADE`, `DEBT`, plus that menu's data |
| server → all | `DICE_ROLLED`, `SHOP_BOUGHT`, `TOLL_PAID`, `INVESTED`, `SUIT_GAINED`, `LEVEL_UP`, `STOCK_TRADED`, `VENTURE_PICKED`, `ARCADE_RESULT`, `BANKRUPT`, `GAME_OVER` | what just happened, for animations and sounds; sent just before the `STATE_SYNC` it belongs to |
| server → sender | `ERROR` | `{message}` |

## Milestones

- [x] **1. Core loop:** room-code lobby, 4-player connections, dice roll, and movement around a ring
- [x] **2. Board graph & UI:** JSON board loader, choosing a direction at forks on the phone, SVG board on the host
- [x] **3. Shops & districts:** buying shops, tolls, investing capital, and monopoly multipliers
- [x] **4. Stocks & suits:** suit collection, Bank salary and level-ups, stock trading on the phone, and stock prices that move
- [x] **5. Polish:** Chance cards and grid, arcade, sound effects on the host, center popups. AI bots were skipped on purpose.

## Known limits

- All state is in memory, so restarting the server ends every game.
- Rooms are never cleaned up.
- If the host tab reloads, it creates a new room.
- If a player disconnects mid-game, play waits for them to come back.
- The host has no target-worth picker yet. It's set through the `START_GAME` payload.
