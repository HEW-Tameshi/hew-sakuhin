"""
通話シグナリング用 WebSocket 接続管理モジュール（app/calls/ws_manager.py）

【このファイルの役割】
- マッチング（matching_id）ごとに、通話待機・通話中の WebSocket 接続を管理し、
  WebRTCシグナリングメッセージを相手当事者へ中継する。
"""

from collections import defaultdict

from fastapi import WebSocket


class CallSignalingManager:
    """マッチング単位の通話シグナリング用 WebSocket 接続マネージャー"""

    def __init__(self) -> None:
        self._rooms: dict[int, list[tuple[WebSocket, str]]] = defaultdict(list)

    async def connect(self, matching_id: int, websocket: WebSocket, user_code: str) -> None:
        await websocket.accept()
        self._rooms[matching_id].append((websocket, user_code))

    def disconnect(self, matching_id: int, websocket: WebSocket) -> None:
        if matching_id not in self._rooms:
            return
        self._rooms[matching_id] = [
            (ws, code) for ws, code in self._rooms[matching_id] if ws is not websocket
        ]
        if not self._rooms[matching_id]:
            del self._rooms[matching_id]

    async def relay_to_peer(
        self,
        matching_id: int,
        sender_websocket: WebSocket,
        payload: dict,
    ) -> None:
        connections = list(self._rooms.get(matching_id, []))
        disconnected: list[WebSocket] = []

        for ws, _ in connections:
            if ws is sender_websocket:
                continue
            try:
                await ws.send_json(payload)
            except Exception:
                disconnected.append(ws)

        for ws in disconnected:
            self.disconnect(matching_id, ws)

    async def broadcast_event(self, matching_id: int, payload: dict) -> None:
        connections = list(self._rooms.get(matching_id, []))
        disconnected: list[WebSocket] = []

        for ws, _ in connections:
            try:
                await ws.send_json(payload)
            except Exception:
                disconnected.append(ws)

        for ws in disconnected:
            self.disconnect(matching_id, ws)


call_ws_manager = CallSignalingManager()
