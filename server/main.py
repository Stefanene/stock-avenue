import socket
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse

from server.engine import GameError
from server.room_manager import Room, create_room, rooms, send

STATIC = Path(__file__).parent.parent / "static"
app = FastAPI()


@app.get("/")
def index():
    return RedirectResponse("/play")


@app.get("/host")
def host_page():
    return FileResponse(STATIC / "host" / "index.html")


@app.get("/play")
def play_page():
    return FileResponse(STATIC / "play" / "index.html")


# Phone events that map straight onto a Game method: (game, player_id, payload) -> None
GAME_ACTIONS = {
    "ROLL_DICE": lambda g, pid, p: g.roll(pid),
    "SELECT_TILE": lambda g, pid, p: g.step(pid, p.get("tile_id")),
    "STEP_BACK": lambda g, pid, p: g.undo(pid),
    "CONFIRM_LANDING": lambda g, pid, p: g.confirm_landing(pid),
    "BUY_SHOP": lambda g, pid, p: g.buy_shop(pid),
    "BUYOUT": lambda g, pid, p: g.buyout(pid),
    "INVEST_SHOP": lambda g, pid, p: g.invest(pid, p.get("shop_id"), p.get("amount")),
    "OPEN_STOCKS": lambda g, pid, p: g.open_stocks(pid),
    "TRADE_STOCK": lambda g, pid, p: g.trade_stock(pid, p.get("district_id"), p.get("delta")),
    "VENTURE_PICK": lambda g, pid, p: g.pick_venture(pid, p.get("index")),
    "VENTURE_ACCEPT": lambda g, pid, p: g.resolve_card(pid, accept=True),
    "ARCADE_SPIN": lambda g, pid, p: g.spin_arcade(pid),
    "DEBT_SELL": lambda g, pid, p: g.debt_sell(pid, p.get("kind"), p.get("id")),
    "DISMISS": lambda g, pid, p: g.dismiss(pid),  # Ⓑ on any popup
}


async def handle(ws: WebSocket, room: Room | None, pid: str | None, event: str, payload: dict):
    """Apply one client event. Returns the (room, player_id) this socket is now bound to."""
    if event == "CREATE_ROOM":
        room = create_room()
        room.host = ws
        await room.sync()
    elif event == "SELECT_BOARD":
        if not room or room.host is not ws:
            raise GameError("Only the host can pick the map")
        room.select_board(payload.get("board_id"))
        await room.sync()
    elif event == "START_GAME":
        if not room or room.host is not ws:
            raise GameError("Only the host can start")
        room.game.start(payload.get("target_worth"))
        await room.toast("Game on!")
        await room.sync()
    elif event == "JOIN_ROOM":
        room = rooms.get(str(payload.get("room_code", "")).strip().upper())
        if not room:
            raise GameError("No such room")
        pid = payload.get("player_id")
        if pid in room.game.players:
            room.game.players[pid].connected = True
        else:
            p = room.game.add_player(str(payload.get("name", "")))
            pid = p.id
            await room.toast(f"{p.name} joined!")
        room.phones[pid] = ws
        await send(ws, "JOINED", {"player_id": pid, "room_code": room.code})
        await room.sync()
    elif event in GAME_ACTIONS:
        if not room or not pid:
            raise GameError("Join a room first")
        GAME_ACTIONS[event](room.game, pid, payload)
        await room.sync()
    else:
        raise GameError(f"Unknown event {event!r}")
    return room, pid


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    room, pid = None, None
    try:
        while True:
            msg = await ws.receive_json()
            try:
                room, pid = await handle(ws, room, pid, msg.get("event"), msg.get("payload") or {})
            except GameError as e:
                await send(ws, "ERROR", {"message": str(e)})
    except WebSocketDisconnect:
        pass
    finally:
        if room and pid and room.phones.get(pid) is ws:
            del room.phones[pid]
            room.game.players[pid].connected = False
            await room.sync()
        if room and room.host is ws:
            room.host = None


def lan_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # no packet sent; just picks the LAN interface
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


if __name__ == "__main__":
    import uvicorn

    ip = lan_ip()
    print(f"\n  TV:     http://{ip}:8000/host\n  Phones: http://{ip}:8000/play\n")
    uvicorn.run(app, host="0.0.0.0", port=8000)
