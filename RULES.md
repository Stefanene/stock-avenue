# Stock Adventures — Complete Game Rules & Reference

**Stock Adventures** (known as *Boom Street* in PAL regions) is a Monopoly-style board game for up to four players where the goal is to reach a target **Net Worth** and return to the Bank, or survive as the last player standing before the bankruptcy limit is met.

---

## 1. Win Conditions & Assets
* **Currency & Caps:** Gold coins (**G**) are the main currency. The maximum amount of gold a player can hold is **999,999G**.
* **Net Worth vs. Ready Cash:** Your **Ready Cash** is the liquid gold on hand used to pay rent, invest, and buy properties. Your **Net Worth** is the combined total of your Ready Cash, Shop values, and Stock values.
* **Winning by Target:** The first player to achieve the board's target **Net Worth** (customizable from 6,000G to 999,000G in Custom Mode) and pass or land on the **Bank** wins the match.
* **Debt & Bankruptcy:** If your Ready Cash drops below **0G** during your turn, you must sell stocks or auction/sell shops to cover the debt.
  * When selling a shop directly to the Bank while in debt, the Bank only pays **75% of the shop's value**.
  * If a player's **Net Worth** drops to **0G** (or they cannot resolve their debt by the end of their turn), they go bankrupt and are eliminated.
  * Once the bankruptcy limit is reached (**1 player** in Tour Mode; customizable up to **Last-Man-Standing** in Custom Mode), the player with the highest **Net Worth** wins (ties are broken in favor of whoever goes *later* in the turn order).

---

## 2. Core Turn Loop, Suits & Promotions
* **Turn Order:** Determined at the start via number machines (highest goes first; ties re-roll).
* **Movement:** Players roll the die and move around the board, choosing their path at intersections and whenever landing on the **Bank**.
* **Collecting Suits:** Passing or landing on **Suit Squares** (Spade, Heart, Diamond, Club) collects that suit. **Suit Yourself** cards act as wild cards that automatically substitute for any missing suit upon reaching the Bank (players can hold up to **9 Suit Yourself** cards at once).
* **Promotions & Salary Formula:** Collecting all four suits and passing or landing on the **Bank** earns a promotion (level up) and a **Salary** payout calculated as:
  * **Base Salary:** Fixed amount per board (usually **250G**)
  * **Promotion Bonus:** `150G × Level before promotion`
  * **Shop Bonus:** `Total Shop Value ÷ 10` (rounded down)
  * **Total Salary:** `Base Salary + Promotion Bonus + Shop Bonus`

---

## 3. Shops & Property Management
* **Buying & Rent:** Landing on an unowned **Shop Square** lets you buy it with Ready Cash (provided your total assets in cash + stocks cover the price). Opponents landing on your shop must pay for goods (rent).
* **Investing:** Landing on a shop you own lets you invest up to **999G per turn** (capped by the shop's **Max Capital** limit), permanently raising both its property value and rent price.
* **Forced Buyouts:** Landing on an opponent's shop lets you force a buyout by paying **5× the shop's current value** in Ready Cash.
* **Trading & Auctions:** Before rolling the die, you can propose shop trades/sales with opponents, sell shops to the Bank, or put a shop up for **Auction** (where the highest bid goes to the owner).

---

## 4. Easy Rules vs. Standard Rules

| Feature | Easy Rules | Standard Rules |
| :--- | :--- | :--- |
| **Districts & Monopolies** | **No districts.** Shop values and max capital increase by owning **adjacent shops in a row**. | Board is divided into **color-coded districts** (usually 4 shops each). Owning multiple shops in a district expands them; owning all shops grants **Domination**, drastically boosting rent and max capital. |
| **Stocks** | **Disabled.** Net Worth relies solely on Ready Cash and Shop values. | **Enabled.** Players can buy up to **99 stocks** per transaction when passing the Bank or landing on a Stockbroker square, and can sell stocks at any time before rolling. |
| **Vacant Plots** | **Disabled.** | **Enabled.** Players can buy vacant lots and build custom facilities on them. |
| **Venture Card Pool** | **105 cards** (23 district/stock cards are removed). | **All 128 cards** are active. |

### Standard Rules: Stock Market Mechanics
* **Driving Prices Up:** Buying **10 or more stocks** in a district at once, or increasing shop values in that district (via investment or Venture Cards), raises that district's stock price.
* **Driving Prices Down:** Selling **10 or more stocks** at once, or decreasing shop values in a district, drops that district's stock price.
* **Dividends:** Whenever any player pays rent at a shop in a district, all stockholders in that district earn a dividend payout proportional to their shares.

---

## 5. Vacant Plots (Standard Rules Only)
Vacant Plots occupy shop slots within districts. You can construct a building immediately upon buying the plot, or **renovate** (change) it into another building type at any time before rolling the die.

* **Construction Cost:** **200G** for all buildings except the **3-Star Shop**, which costs **1,000G**.
* **Renovation Fee:** Changing an existing building into a different type costs a **150G surcharge** on top of the new building's construction cost.

| Building | Build Cost | Effect When Owner Lands | Effect When Opponent Lands / Passes |
| :--- | :--- | :--- | :--- |
| **Checkpoint** | 200G | Owner may invest capital in **any** shop they own. | Opponents must pay the toll **even when passing** (starts at 10G and increases by +10G each time someone passes/lands). |
| **Circus** | 200G | Owner may invest **100G** to upgrade the Circus (up to 3 times), raising its fee from **100G -> 500G -> 1,000G -> 2,000G**. | Opponents landing here pay the current Circus fee. |
| **Balloonport** | 200G | Owner may warp to **any square** on the board for free. | Opponents landing here pay the toll (`0.1%` of owner's total shop value, or base fee). |
| **Tax Office** | 200G | Owner gains a bonus equal to **5% of their own Net Worth**. | Opponents landing here must pay **10% of their Net Worth** to the owner. |
| **Home** | 200G | All other players are immediately warped to this square. | Opponents landing here pay **`30G × Owner's Level`** to the owner. |
| **Estate Agency** | 200G | Owner may buy **any unowned shop** on the board (if any remain). | Acts as a **Take-a-Break** square (all of the opponent's shops close until their next turn). |
| **3-Star Shop** | 1,000G | Functions as a standard shop (starts at **1,000G** value); owner may invest in any shop they own. | Opponents landing here pay rent just like a normal shop. |

---

## 6. Board Squares & Arcade Minigames

### Special Board Squares
* **Suit Square:** Collects Spade, Heart, Diamond, or Club when passed; landing on it draws a Venture Card.
* **Change-of-Suit Square:** Gives its current suit when passed, then cycles to the next suit in order.
* **Venture Square (?):** Draws a Venture Card upon landing.
* **Take-a-Break Square:** Closes all of your shops (opponents pay 0G rent) until the start of your next turn.
* **Boon / Boom Squares:** Grants the player a **20% (Boon)** or **50% (Boom)** commission on all rent payments made anywhere on the board until their next turn.
* **Roll-On Square:** Immediately roll the die and move again.
* **Stockbroker Square:** Allows buying stocks upon landing (Standard Rules).
* **Arcade Square:** Triggers one of four minigames.
* **Backstreet / One-Way Alley:** Teleports the player to a linked exit square and continues their movement.
* **Cannon Square:** Blasts the player onto a square occupied by another player (triggers Bank or Suit collection if blasted onto those squares, but does not trigger shop rent).
* **Switch / Lift / Magmalice Squares:** Board-specific gimmicks that rotate/shift map paths (Switch) or transport players across isolated sections and end their turn (Lift / Magmalice).

### Arcade Minigames
1. **Round the Blocks (Slots):** Match three **7s** (`500G × Level`), **Warp Pipes/Wings** (warp anywhere), **Stocks** (bonus district shares), **Suit Yourself** icons (1 Suit Yourself card), or **Mushrooms/Slimes** (`50G × Level`).
2. **Memory Block:** Pick from a grid of blocks to win a **1-Up** (+10% value to all your shops), **Coins** (`10G × Level`), a **Suit Yourself** card, **5 Stocks**, or hit a **Bowser** card (-5% value to all your shops).
3. **Dart of Gold:** Throw one dart to select a prize/penalty (Treasure Chest `100G × Level`, Coins `10G` or `30G × Level`, Stocks, +5% shop value, Suit Yourself card, or -5% Bowser penalty) and a second dart to determine whether it applies to a single player or **everyone**.
4. **Slurpodrome:** All four players back one of five racing Slimes. Chests on the track award `20G` coins, speed boosts, or Mimic knockouts; the winning Slime's backer earns `100G × Level` plus collected coins (rewards are doubled in Easy Rules).

---

## 7. Venture Cards & 8×8 Grid Rules

### Venture Grid Mechanics
* Landing on a **Venture Square** or **Suit Square** opens an **8×8 grid (64 panels)**.
* Claimed panels turn the player's color. Forming straight lines of your color (horizontal, vertical, or diagonal) awards instant gold bonuses:
  * **4 in a row:** 10G per square (**40G**)
  * **5 in a row:** +50G bonus
  * **8 in a row:** **200G**
* Once all 64 panels are flipped, the board resets.
* **Rarity & Tiebreakers:** Cards **#101–#128** are rare high-impact cards. If a Venture Card targets "1st place" or "last place" during a tie, whoever goes *earliest* in the turn order is treated as lowest-ranking, and whoever goes *latest* is treated as highest-ranking.

### Complete List of All 128 Venture Cards
*(**Bold** = Standard Rules only; *Italics* = Optional effect the player can decline)*

| # | Card Effect |
| :--- | :--- |
| **1** | Choose which direction to move on your next turn. |
| **2** | Roll the die again and move forward. |
