import random
import string

from fastapi import WebSocket

from server.engine import Game, GameError, list_boards, load_board


DEFAULT_BOARD = "lantern_bay"
BOARDS = list_boards()  # board_id -> name; read once at startup


async def send(ws: WebSocket | None, event: str, payload: dict) -> None:
    if ws is None:
        return
    try:
        await ws.send_json({"event": event, "payload": payload})
    except Exception:
        pass  # socket died; its receive loop will clean up


class Room:
    def __init__(self, code: str):
        self.code = code
        self.board_id = DEFAULT_BOARD
        self.game = Game(load_board(DEFAULT_BOARD))
        self.host: WebSocket | None = None
        self.phones: dict[str, WebSocket] = {}  # player_id -> socket

    async def broadcast(self, event: str, payload: dict) -> None:
        for ws in [self.host, *self.phones.values()]:
            await send(ws, event, payload)

    async def toast(self, message: str) -> None:
        await self.broadcast("TOAST_ALERT", {"message": message})

    def select_board(self, board_id: str) -> None:
        if board_id not in BOARDS:  # also keeps arbitrary paths out of load_board
            raise GameError("Unknown map")
        self.game.set_board(load_board(board_id))
        self.board_id = board_id

    async def sync(self) -> None:
        g = self.game
        for event, payload in g.events:
            await self.broadcast(event, payload)
        g.events.clear()
        await self.broadcast("STATE_SYNC", {"room_code": self.code, "board_id": self.board_id, "boards": BOARDS, **g.state()})
        if prompt := g.prompt():
            await send(self.phones.get(g.active.id), "PLAYER_PROMPT", prompt)


rooms: dict[str, Room] = {}


def create_room() -> Room:
    while (code := "".join(random.choices(string.ascii_uppercase, k=4))) in rooms:
        pass
    rooms[code] = Room(code)
    return rooms[code]
