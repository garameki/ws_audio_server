import asyncio
import datetime
import json
import os
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly
import websockets
from faster_whisper import WhisperModel

# --- ネットワーク・音声設定 ---
UDP_IP = "10.255.255.1"
UDP_PORT = 7355
WS_HOST = "10.255.255.1"
WS_PORT = 8002
SAMPLE_RATE = 48000

# --- 区切り設定 ---
SILENCE_TIMEOUT = 0.5      # 0.5秒途絶えたら即座に1交信として確定
MAX_CHUNK_SEC = 8.0        # 長すぎる交信は8秒で一度区切る
MIN_AUDIO_SEC = 0.6        # 0.6秒以上の交信を拾う（短い "Roger" 等も拾う）
RMS_THRESHOLD = 30.0       # 遠い機体の小さな声も拾えるようしきい値を大幅に下げた

# --- ログ出力先（ルート直下の logs/airband_ws.log に固定） ---
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "airband_ws.log")

MODEL_SIZE = "small.en"
INITIAL_PROMPT = (
    "Air traffic control communication in Japan. "
    "Tokyo Control, Tokyo Approach, Haneda Tower, Narita, Yokota. "
    "Japan Air, All Nippon, Skymark, Peach, Jetstar, United, Delta, Korean Air. "
    "Flight level, cleared, contact, runway, heading, squawk, roger."
)

print(f"Loading Whisper model ({MODEL_SIZE})...")
whisper_model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
print("Whisper model loaded!")

sos = butter(N=4, Wn=[300, 3000], btype="bandpass", fs=SAMPLE_RATE, output="sos")
zi = np.zeros((sos.shape[0], 2), dtype=np.float32)

connected_clients = set()
audio_buffer = []
last_voice_time = 0.0
transcribe_queue = asyncio.Queue()  # 切り出した音声を順番に溜めるキュー


def run_whisper_sync(pcm_48k_float: np.ndarray) -> str:
    """別スレッドで実行するWhisper推論処理"""
    pcm_16k = resample_poly(pcm_48k_float, up=1, down=3)
    
    # クリップごとに音量を正規化（小さな声の機体でもWhisperが聞き取りやすくする）
    max_val = np.max(np.abs(pcm_16k))
    if max_val > 0:
        pcm_16k = (pcm_16k / max_val) * 0.9
    pcm_16k = pcm_16k.astype(np.float32)

    segments, _ = whisper_model.transcribe(
        pcm_16k,
        language="en",
        initial_prompt=INITIAL_PROMPT,
        vad_filter=False,
        beam_size=5
    )
    return " ".join([seg.text.strip() for seg in segments]).strip()


async def audio_cutter():
    """音声の区切りを監視し、確定したクリップを即座にキューへ放り込む"""
    global audio_buffer

    while True:
        await asyncio.sleep(0.05)
        if not audio_buffer:
            continue

        now = asyncio.get_running_loop().time()
        total_samples = sum(len(c) for c in audio_buffer)
        duration = total_samples / SAMPLE_RATE

        if (now - last_voice_time) >= SILENCE_TIMEOUT or duration >= MAX_CHUNK_SEC:
            chunks = audio_buffer
            audio_buffer = []  # 推論を待たずに即座にバッファを空にして次の交信に備える

            if duration < MIN_AUDIO_SEC:
                continue

            full_audio = np.concatenate(chunks)
            await transcribe_queue.put((full_audio, duration))


async def whisper_worker():
    """キューに入った音声を順番に取り出してすべて文字起こしする"""
    while True:
        full_audio, duration = await transcribe_queue.get()
        q_size = transcribe_queue.qsize()
        print(f"[DEBUG] Transcribing {duration:.1f}s (Queue: {q_size})...")

        try:
            text = await asyncio.to_thread(run_whisper_sync, full_audio)
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if text:
                log_line = f"[{timestamp}] ({duration:.1f}s) {text}"
                print(log_line)
                with open(LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(log_line + "\n")

                # ▼ 接続中のブラウザへ文字起こし結果をJSON文字列で送信
                if connected_clients:
                    payload = json.dumps({
                        "type": "transcription",
                        "timestamp": timestamp,
                        "duration": round(duration, 1),
                        "text": text
                    }, ensure_ascii=False)
                    websockets.broadcast(connected_clients, payload)

        except Exception as e:
            print(f"Whisper error: {e}")
        finally:
            transcribe_queue.task_done()

class UdpAudioProtocol(asyncio.DatagramProtocol):
    def datagram_received(self, data, addr):
        global zi, last_voice_time

        audio_int16 = np.frombuffer(data, dtype=np.int16)
        audio_float = audio_int16.astype(np.float32)
        filtered, zi = sosfilt(sos, audio_float, zi=zi)
        filtered_boosted = np.clip(filtered * 2.0, -32768, 32767)

        if connected_clients:
            out_bytes = filtered_boosted.astype(np.int16).tobytes()
            websockets.broadcast(connected_clients, out_bytes)

        rms = np.sqrt(np.mean(filtered_boosted ** 2))
        if rms > RMS_THRESHOLD:
            last_voice_time = asyncio.get_running_loop().time()
            audio_buffer.append(filtered_boosted)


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
    await loop.create_datagram_endpoint(
        lambda: UdpAudioProtocol(),
        local_addr=(UDP_IP, UDP_PORT)
    )
    print(f"Listening for GQRX UDP on {UDP_IP}:{UDP_PORT}...")

    asyncio.create_task(audio_cutter())
    asyncio.create_task(whisper_worker())

    async with websockets.serve(ws_handler, WS_HOST, WS_PORT):
        print(f"WebSocket audio server running on ws://{WS_HOST}:{WS_PORT}")
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Server stopped.")

