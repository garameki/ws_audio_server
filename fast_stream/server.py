import asyncio
import json
import numpy as np
from scipy.signal import butter, sosfilt
import websockets

# 設定（GQRXのUDP出力設定に合わせる）
UDP_IP = "10.255.255.1"   # VPNの待ち受けIP（全インターフェースなら "0.0.0.0"）
UDP_PORT = 7355
WS_HOST = "10.255.255.1"
WS_PORT = 8002            # Icecast2(8001)と被らないポート番号
SAMPLE_RATE = 48000       # GQRXのデフォルトサンプリングレート

# GQRX リモートコントロール設定（SSHポートフォワーディングの待ち受け先）
GQRX_HOST = "10.255.255.1"
GQRX_PORT = 7356

# 送信バッファの許容上限（バイト数：48kHz 16bit mono で約0.2秒分 = 19200バイト）
MAX_WRITE_BUFFER = 19200

# バンドパスフィルタの設計（300Hz 〜 3000Hz）
sos = butter(N=4, Wn=[300, 3000], btype="bandpass", fs=SAMPLE_RATE, output="sos")
# パケット間でフィルタの連続性を保つための状態変数（ブチブチ音防止）
zi = np.zeros((sos.shape[0], 2), dtype=np.float32)

# 接続中のブラウザ（WebSocketクライアント）一覧
connected_clients = set()


async def send_gqrx_command(freq: int, mode: str, width: int = None) -> str:
    """GQRX(10.255.255.1:7356)へTCPで周波数と変調モードの変更コマンドを送る"""
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(GQRX_HOST, GQRX_PORT),
            timeout=2.0
        )

        # 1. 周波数変更コマンド送信
        writer.write(f"F {freq}\n".encode("ascii"))
        await writer.drain()
        res_f = (await asyncio.wait_for(reader.readline(), timeout=2.0)).decode("ascii", errors="ignore").strip()

        # 2. 変調モード変更コマンド送信（指定がある場合）
        res_m = "RPRT 0"
        if mode:
            if width is not None and width > 0:
                cmd = f"M {mode} {width}\n"
            else:
                cmd = f"M {mode}\n"

            writer.write(cmd.encode("ascii"))
            await writer.drain()
            res_m = (await asyncio.wait_for(reader.readline(), timeout=2.0)).decode("ascii", errors="ignore").strip()

        writer.close()
        await writer.wait_closed()

        if "RPRT 0" in res_f and "RPRT 0" in res_m:
            return f"変更完了: {freq / 1_000_000:.3f} MHz ({mode})"
        else:
            return f"GQRX応答エラー: F={res_f}, M={res_m}"

    except Exception as e:
        return f"GQRX接続エラー（トンネルを確認してください）: {e}"


async def auto_squelch(margin: float = 4.0):
  reader, writer = await asyncio.open_connection("10.255.255.1", 7356)
  try:
    samples = []
    # 0.1秒ごとに5回、現在の信号強度（dBFS）を取得
    for _ in range(5):
      writer.write(b"l STRENGTH\n")
      await writer.drain()
      line = await reader.readline()
      val = float(line.decode("ascii").strip())
      samples.append(val)
      await asyncio.sleep(0.1)

    # 一番低い値（無信号時のノイズフロア）を採用し、マージンを足す
    noise_floor = min(samples)
    target_sql = round(noise_floor + margin, 1)

    # スケルチを設定
    cmd = f"L SQL {target_sql:.1f}\n"
    writer.write(cmd.encode("ascii"))
    await writer.drain()
    resp = await reader.readline()

    return f"Auto Squelch: {target_sql} dBFS (Noise: {noise_floor:.1f} dBFS)"
  finally:
    writer.close()
    await writer.wait_closed()

async def open_squelch(target_sql: float = -150.0):
  try:
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection("10.255.255.1", 7356), timeout=2.0
    )
  except Exception as e:
    return f"Squelch Open Error: Gqrxに接続できませんでした ({e})"

  try:
    # -150.0 dBFS を設定してスケルチを完全に開放する
    cmd = f"L SQL {target_sql:.1f}\n"
    writer.write(cmd.encode("ascii"))
    await writer.drain()

    resp = await asyncio.wait_for(reader.readline(), timeout=2.0)
    resp_str = resp.decode("ascii").strip()

    if resp_str == "RPRT 0":
      return f"Squelch Opened ({target_sql:.1f} dBFS)"
    else:
      return f"Squelch Open Failed: {resp_str}"
  except Exception as e:
    return f"Squelch Open Error: 通信中にエラーが発生しました ({e})"
  finally:
    writer.close()
    await writer.wait_closed()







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

        # 4. 送信バッファが溜まっていないクライアントにだけ送信（遅延蓄積防止）
        for ws in list(connected_clients):
            try:
                transport = getattr(ws, "transport", None)
                if transport is not None and transport.get_write_buffer_size() > MAX_WRITE_BUFFER:
                    # ネットワークが詰まっている場合はこのパケットを破棄して追いつく
                    continue
                asyncio.create_task(ws.send(out_bytes))
            except Exception:
                pass


async def ws_handler(websocket):
    connected_clients.add(websocket)
    print(f"Client connected. Total: {len(connected_clients)}")
    try:
        # ブラウザから届くメッセージ（周波数変更コマンドなど）を待ち受ける
        async for message in websocket:
            if isinstance(message, str):
                try:
                    data = json.loads(message)
                    if data.get("type") == "tune":
                        freq = int(data["freq"])
                        mode = str(data.get("mode", ""))
                        # width があれば整数に変換、なければ None
                        raw_width = data.get("width")
                        width = int(raw_width) if raw_width is not None else None
                        print(f"Tune request: {freq} Hz, Mode: {mode}")

                        # GQRXへコマンド送信し、結果を全クライアントに通知
                        status_msg = await send_gqrx_command(freq, mode, width)
                        print(status_msg)
                        websockets.broadcast(connected_clients, status_msg)

                    elif data.get("type") == "squelch":
                        mode = str(data.get("mode",""))
                        if mode == "AUTO":
                            status_msg = await auto_squelch(margin=4.0)
                            print(status_msg)
                            # 必要ならクライアントへ結果を返信
                            # await websocket.send(json.dumps({"type": "status", "msg": status_msg}))

                        elif mode == "OPEN":
                            status_msg = await open_squelch()
                            print(status_msg)
                            # 必要ならクライアントへ結果を返信
                            # await websocket.send(json.dumps({"type": "status", "msg": status_msg}))
                        else:
                            print("変なボタン押された")




                except Exception as e:
                    print(f"Invalid command received: {e}")
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        connected_clients.discard(websocket)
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

