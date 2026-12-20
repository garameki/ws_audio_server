import asyncio
import numpy as np
from scipy.signal import butter, sosfilt
import websockets

# 設定（GQRXのUDP出力設定に合わせる）
UDP_IP = "10.255.255.1"   # VPNの待ち受けIP（全インターフェースなら "0.0.0.0"）
UDP_PORT = 7355
WS_HOST = "10.255.255.1"
WS_PORT = 8002            # Icecast2(8001)と被らないポート番号
SAMPLE_RATE = 48000       # GQRXのデフォルトサンプリングレート

# バンドパスフィルタの設計（300Hz 〜 3000Hz）
sos = butter(N=4, Wn=[300, 3000], btype="bandpass", fs=SAMPLE_RATE, output="sos")
# パケット間でフィルタの連続性を保つための状態変数（ブチブチ音防止）
zi = np.zeros((sos.shape[0], 2), dtype=np.float32)

# 接続中のブラウザ（WebSocketクライアント）一覧
connected_clients = set()


class UdpAudioProtocol(asyncio.DatagramProtocol):
    def datagram_received(self, data, addr):
        global zi
        if not connected_clients:
            return

        # 1. 受信したバイト列(s16le)をNumPy配列(float32)に変換
        audio_int16 = np.frombuffer(data, dtype=np.int16)
        audio_float = audio_int16.astype(np.float32)

        # 2. バンドパスフィルタ適用（ziを引き継いで滑らかに処理）
        filtered, zi = sosfilt(sos, audio_float, zi=zi)

        # 3. 音量を少し持ち上げ（2.0倍）、クリッピング防止してint16バイト列に戻す
        filtered = np.clip(filtered * 2.0, -32768, 32767).astype(np.int16)
        out_bytes = filtered.tobytes()

        # 4. 接続中の全ブラウザへバイナリデータとして即座に送信
        websockets.broadcast(connected_clients, out_bytes)


async def ws_handler(websocket):
    connected_clients.add(websocket)
    print(f"Client connected. Total: {len(connected_clients)}")
    try:
        await websocket.wait_closed()
    finally:
        connected_clients.remove(websocket)
        print(f"Client disconnected. Total: {len(connected_clients)}")


async def main():
    loop = asyncio.get_running_loop()

    # UDP待ち受け開始
    transport, _ = await loop.create_datagram_endpoint(
        lambda: UdpAudioProtocol(),
        local_addr=(UDP_IP, UDP_PORT)
    )
    print(f"Listening for GQRX UDP on {UDP_IP}:{UDP_PORT}...")

    # WebSocketサーバー開始
    async with websockets.serve(ws_handler, WS_HOST, WS_PORT):
        print(f"WebSocket audio server running on ws://{WS_HOST}:{WS_PORT}")
        await asyncio.Future()  # 永久に待機


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Server stopped.")

