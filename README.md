# Web Socketによるストリーミングと文字起こし
## フォルダ構成
```
ws_audio_server/              <-- リポジトリのルート（~/airband_ws）
├── venv/                     <-- 仮想環境（Git管理外）
├── logs/                     <-- ここにログが集約される（Git管理外）
│   └── airband_ws.log
├── .gitignore
├── README.md
├── fast_stream/
│   ├── server.py
│   ├── player.xhtml
│   └── requirements.txt
└── transcribe_stream/
    ├── server.py
    ├── player_with_transcribe.xhtml
    └── requirements.txt
```
## 説明
```
player*.html ........... ストリーミング再生用（ダブルクリックで聞く）
fast_stream/ .......... ただのストリーミングサーバー(爆速)
transcribe_stream/ .... 文字起こしサーバー（ストリーミングも行う）
requirements.txt ...... その仮想環境（venv）で動かしているPythonライブラリとバージョンの一覧表（設計図）
```

## conoHaVPS（Ubuntu）で専用の仮想環境を作って爆速ストリーミングを起動するまでの手順

1. 作業フォルダと venv の作成・有効化

>bash
```
# 作業用ディレクトリを作成して移動（既存のフォルダがあればそこでもOKです）
mkdir -p ~/airband_ws
cd ~/airband_ws

# 仮想環境（venv）を作成
python3 -m venv venv

# 仮想環境を有効化（プロンプトの先頭に (venv) と表示されます）
source venv/bin/activate
```

2. ライブラリのインストール（venv 内）

仮想環境が有効な状態で、必要なライブラリをインストールします。  
>bash
```
pip install --upgrade pip
pip install websockets numpy scipy
```

上記は以下でもできます
```
pip install --upgrade pip
pip install -r requirements.txt
```

3. サーバーの起動

>bash
```
python server.py
```
※仮想環境内なので python3 ではなく python で動きます。また、今お使いの screen セッションの中で source venv/bin/activate してから起動しておけば、ターミナルを閉じても裏で動き続けます。

### 補足(`screen`を使う場合)

手順（新しく開いた screen の中で実行）
0. 新しいscreenに入る
>bash
```
screen -S ws_audio
```

1. 作業フォルダへ移動して仮想環境を有効化する  
>bash
```
cd ~/airband_ws
source venv/bin/activate
```
これでプロンプトの先頭に再び (venv) が表示されます。  

2. そのままサーバースクリプトを起動する  
>bash
```
python server.py
```

3. screen から抜ける（デタッチする）  
起動を確認したら、キーボードで Ctrl + a を押したあと、指を離して d を押せば、venv が有効でスクリプトが動いた状態のままバックグラウンドに維持されます。


### 💡 1行で一発起動する小技（次回以降用）

次回から screen を新しく作る際は、以下のように仮想環境の有効化とスクリプトの実行を && で繋いで screen に直接渡すと、手作業で source を打つ手間が省けます。
>bash
```
screen -S ws_audio bash -c "cd ~/airband_ws && source venv/bin/activate && python server.py"
```


### 確認コマンド（気になる場合）

仮想環境が有効な (venv) の状態で以下を打つと、どちらを打っても同じ仮想環境内のPythonが呼ばれていることが確認できます。
>bash
```
which python
which python3
```
どちらも /home/osaru/airband_ws/venv/bin/python... と表示されればバッチリです。

## ストリーミングを再生する
## クライアント（`radio.html`）について
### 主な特徴
* **超低遅延リアルタイム再生:** GQRXのUDP出力をダイレクトに処理し、ローカルスピーカー出力よりも早いレスポンスで再生します。
* **リモート周波数・モード切り替え:** ブラウザ上のボタンからWebSocket経由（JSON）でGQRXの受信周波数や変調モード（AM / FM / WFM）を即座に切り替えられます。
* **モバイル回線対応の自動遅延補正:** Wi-FiテザリングやVPN環境下でのパケット揺らぎ（ジッター）を吸収し、遅延が一定値（0.85秒）を超えると古い再生キューを破棄して最新音声へ自動追従します。

~~webSocket経由で届く生のPCMデータ（48kHz / 16bit / モノラル）を、Web Audio API で即座に再生するHTMLファイルの完全版です。~~  
このコードを player.html(またはplayer_with_transcribe.html) として保存し、VPNに繋がったPCやスマホのブラウザで開いて「再生開始」ボタンを押すだけで、遅延ほぼゼロでエアバンド音声が流れます。  

### ブラウザ側プレイヤーplayer.html
* 開き方（重要）：この player.html は、手元のPCやスマホのローカルフォルダに保存してダブルクリックで直接開く（file:///...） だけで動きます。
  + ※注意：もし https:// のWebサーバーにこのHTMLを置くと、ブラウザのセキュリティ制限（Mixed Content）により非暗号化の ws://10.255.255.1:8002 への接続がブロックされます。ローカルファイルで開くか、http:// 経由で開いてください。
  + 遅延が溜まらない仕組み：if (nextPlayTime < now) の処理を入れているため、GQRXのスケルチが何分閉じていても、次に電波を受信した瞬間に「現在時刻＋0.05秒」から即座に再生が始まります。

### スマホにhtmlを取り込み、実行する手順(githubリポジトリが非公開の場合)
1. githubリポジトリの`fast_stream/player`をクリックして、Rawボタンを押す。これをコピー。
2. Windowsのデスクトップにペースト。
3. WindowsのPowerShellにて`ipconfig | Select-String -Context 2,4 "VPN|TAP|SoftEther|OpenVPN|PPP"`で、PCのVPN_IPを確認しておく
4. WindowsでThonnyを起動する
5. 画面下の 「シェル（Shell）」 欄（>>> と出ている場所）に`import os, http.server; os.chdir(r"C:\Users\UserName\Desktop"); http.server.test(HandlerClass=http.server.SimpleHTTPRequestHandler, port=8000,bind="0.0.0.0")`を入力してリターン(画面に Serving HTTP on 0.0.0.0 port 8000 (http://0.0.0) ... と出ればOK)
6. スマホに`termux`をインストールする
7. `temux-setup-storage'を実行。スマホのストレージ（Downloadフォルダなど）へのアクセス許可（ポップアップが出たら「許可」）
8. 'curl -o ~/storage/downloads/airband_live_server.html http://PCのVPN_IP:8000/airband_live_server.html'を実行
9. (Thonnyの`STOP`ボタンを押す)
10. `pkg update -y && pkg upgrade -y && pkg install -y python`を実行
11. `python -m http.server 8080 -d ~/storage/downloads`を打つ
12. chrome(ブラウザ)のURL欄に`http://127.0.0.1:8080/airband_live_server.html`を入力する

## 鳴らない場合の確認点
1. socketサーバーが動いているか
2. GQRXが動いているか
3. GQRXマシン、Windows、スマホすべてがVPNにつながっているか
4. スマホがBluetoothテザリングになっていないか(Wifiにつないでください。Wi-fiテザリングでもOK)
 
**以上ここまでが`fast_stream/`の使い方でした。**

## 文字起こしストリーミングの手順
ConoHa VPS（~/airband_ws）の仮想環境を有効化した状態で faster-whisper を入れます（すでに別環境にある場合も、この venv 内に揃えると管理が楽です）。
>bash
```
cd ~/airband_ws
source venv/bin/activate
#fast_stream/のライブラリに加えて以下をインストール
pip install faster-whisper
```

2. 文字起こし統合版スクリプト（transcribe_server/server.py）

運用のポイント（ConoHa VPSのスペックに合わせて調整）

* モデルのサイズ（MODEL_SIZE）：
  + 最初は軽く動く "base.en"（英語専用ベースモデル）にしてあります。
  + VPSのCPUやメモリに余裕があり、もう少し便名の**精度を上げたい場合は "small.en" に書き換えてみてください**（英語専用モデル .en は日本語混じりの通常モデルより航空英語の精度と速度が優秀です）。
* ログの確認：
  + 交信が終わるたびに画面（screen）にリアルタイム表示され、同時に airband_ws.log にも自動で追記されていきます。
* 将来的な拡張（ブラウザへの字幕表示）：
  + このままさらに発展させると、文字起こしされた text を同じWebSocket経由でJSONとしてブラウザに送り、player.html の画面上にリアルタイム字幕として表示することも数十行で追加できます。

実際にこの統合スクリプトを動かしてみて、バンドパス済み音声での faster-whisper の認識具合や、VPSのCPU負荷はどうでしょうか？  
もし問題なく動いたら、次は「文字起こし結果をリアルタイムで player.html の画面にも字幕表示する機能」を追加しましょうか？  


atode kokowo hennshuu shitekudasai
```

劇的に改善する 3 つのポイント

• transcribe_queue（待ち行列）の導入：管制官が喋った直後にパイロットがすぐ返答しても、切り出し役（audio_cutter）が即座に次を録音してキューに積むため、連続交信の取りこぼしがゼロになります。
• RMS_THRESHOLD = 30.0 ＋ クリップごとの音量正規化：150.0 から 30.0 に下げたことで遠くの小さな声も拾い、さらにWhisperへ渡す直前にそのクリップの最大音量に合わせて自動増幅（正規化）するため、小さな声の便名もはっきり認識されます。
• MIN_AUDIO_SEC = 0.6："Roger" や "Japan Air 123" だけの短い返答も逃さず拾います。
※もし動かしてみて Queue: 5 のように待ち行列がどんどん溜まっていく（VPSのCPUに対して small.en が少し重すぎる）場合は、MODEL_SIZE = "base.en" にすると処理速度が約 3 倍になり、リアルタイムに追いつくようになります。
この改善版を動かしてみて、以下の点について様子を教えてください。
• 交信の拾える回数と Queue の溜まり具合（small.en で処理が追いついているか）
• 遠くの機体（小さな声）の認識精度
結果次第で、RMS_THRESHOLD やモデルサイズの微調整をご案内できます。
```


## エアバンド音声 リアルタイム配信＆文字起こしサーバー

UDPで受信した航空無線（エアバンド）のPCM音声に対し、ノイズ除去・音量増幅を行った上でWebSocketクライアントへリアルタイム配信し、並行して `faster-whisper` による高精度な音声認識（文字起こし）とログ保存を行う非同期Pythonサーバーです。

### 主な特徴

#### 1. 音声配信と文字起こしの完全非同期・ノンブロッキング処理
* **リアルタイム配信の遅延ゼロ**: `asyncio` と `asyncio.Queue` を活用し、音声の受信・配信ループから重いAI推論処理（Whisper）を完全に切り離しています。
* **取りこぼし防止設計**: 音声の区切りを検出すると即座にバッファを空にしてキューへ渡し、別スレッド（`asyncio.to_thread`）で順次文字起こしを実行するため、連続した交信でも音声の欠損が発生しません。

#### 2. 航空無線（エアバンド）に特化した信号処理（DSP）
* **バンドパスフィルタ**: `scipy.signal.butter`（4次バターワースフィルタ）により、人の声の帯域（**300Hz〜3000Hz**）のみを抽出し、AM無線特有の低いハムノイズや高周波の耳障りなノイズをカットしています。
* **連続ストリーミング対応**: フィルタの内部状態（`zi`）をパケット間で引き継ぐことで、UDPパケットの境界で発生するプチプチというクリックノイズを防いでいます。
* **2段階の音量最適化**:
  * 配信用：フィルタ後にゲインを2倍（`×2.0`）に増幅して聞き取りやすく調整。
  * 認識用：切り出したクリップごとにピーク正規化（最大音量を `0.9` に統一）を行い、遠くを飛ぶ航空機の小さな音声でもWhisperが正確に認識できるよう工夫されています。

#### 3. 航空管制（ATC）の特性に合わせた発話区間検出（VAD）
* **絶妙なタイムアウト設定**: 無音が **0.5秒**（`SILENCE_TIMEOUT`）続くと即座に1交信として確定し、レスポンスを高速化しています。
* **短文・長文の両対応**: 
  * 最小 **0.6秒**（`MIN_AUDIO_SEC`）から拾うため、「Roger」などの短い応答も逃しません。
  * 最大 **8.0秒**（`MAX_CHUNK_SEC`）で強制的に区切ることで、長時間の交信によるメモリ圧迫や推論の遅延を防ぎます。
* **低しきい値設定**: `RMS_THRESHOLD = 30.0` と低めに設定されており、微弱な電波の交信も積極的に検知します。

#### 4. 日本の空域に最適化されたWhisper設定
* **軽量・高速推論**: `small.en` モデルをCPU上で `int8` 量子化して動作させることで、GPUがない環境（VPSなど）でも実用的な速度で文字起こしを行います。
* **ATC専用プロンプト（`INITIAL_PROMPT`）**: 日本の管制機関（Tokyo Control, Haneda Tower等）、航空会社（Japan Air, All Nippon, Peach等）、航空用語（Flight level, Squawk等）を事前知識として与えることで、固有名詞の誤認識（空耳）を大幅に抑制しています。

### データ処理パイプライン

```text
[GQRX / SDR] 
   │ (UDP: 48kHz / 16bit PCM)
   ▼
[バンドパスフィルタ (300-3000Hz) & 2倍増幅]
   ├──► [WebSocket Broadcast] ──► ブラウザ / クライアントへ即座に音声配信
   │
   └──► [RMS音量判定 & バッファリング]
           │ (0.5秒の無音 または 8.0秒経過で確定)
           ▼
        [asyncio.Queue] (ノンブロッキング受け渡し)
           │
           ▼ (別スレッド実行)
        [16kHzリサンプリング & ピーク正規化]
           │
           ▼
        [faster-whisper (small.en / int8)]
           │
           ▼
        [コンソール出力 & airband_ws.log へ追記]
```


## 1点だけ確認（システム側の依存ツール）

もしスクリプト内で音声のデコードや変換に ffmpeg（subprocess などで外部コマンドとして呼び出している場合）を使っているなら、  
pip で入るライブラリではないため requirements.txt には書けません。  
その場合は、README.md に「事前に sudo apt install ffmpeg が必要」と一言メモを書いておくと、別サーバーへ移行するときにハマらずに済みます。  
※ Python内で import しているものがその4つだけなら、上記の requirements.txt で過不足なく完璧です。  


# 追伸
## 成功の要となった5つのポイントをまとめます。

### 1. VPN 内の安全な中継窓口：10.255.255.1（ループバック IP）

* 役割：VPS のループバックインターフェース（lo）に割り当てた、VPN 接続者だけがアクセスできる専用の待ち受け住所です。
* ポイント：
  + 外部インターネット（グローバル IP）には一切公開されないため、ファイアウォール設定やセキュリティリスクを最小限に抑えられます。
  + VPS 再起動時に消えないよう、Netplan（/etc/netplan/99-loopback.yaml）で永続化しておくことが不可欠です。

### 2. ~~独立した仮想 HUB による Chromebook の IP 固定（HUB_CHROMEBOOK)~~

* 役割：既存のスマホ用 HUB とカスケード（L2接続）せず、Chromebook 専用の独立した仮想 HUB を作って分離しました。
* ポイント：
  + OpenVPN の net30 仕様上、IP の払い出しには 4個ワンセットの DHCP 範囲（例：.10〜.13） が必要です。これにより毎回 192.168.40.13 に固定されます。
  + SecureNAT が有効な HUB 同士は仮想 L3 スイッチと競合するため、端末間を直接つなぐのではなく 10.255.255.1（VPS）をハブ（中継点）にする設計 が最もシンプルで安定します。

### 3. SSH リバースポートフォワーディングと GatewayPorts

* 役割：Chromebook 内部で待ち受けている GQRX（127.0.0.1:7356）を、VPS の 10.255.255.1:7356 へと安全に引き出しています。
* 必須の2要素：
	1. VPS 側の /etc/ssh/sshd_config.d/99-gatewayports.conf：GatewayPorts clientspecified を設定しないと、VPS が強制的に 127.0.0.1:7356 に閉じ込めてしまい、スマホからの接続が Connection refused になります。
	2. Chromebook 側のエイリアス（gqrx-tunnel）：公開鍵認証を済ませた上で、-f -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -R 10.255.255.1:7356:127.0.0.1:7356 osaru@10.255.255.1 を使うことでバックグラウンドで安定維持できます。

### 4. GQRX 側の設定ファイル（~/.config/gqrx/default.conf）の整合性

* 役割：GQRX のリモートコントロール機能（TCP 7356番）を正しく待ち受け状態にします。
* ハマりやすいポイント：
  + SSH トンネル経由で接続する場合、GQRX からは「自分自身（127.0.0.1）」からのアクセスに見えるため、allowed_hosts は ::ffff:127.0.0.1, 127.0.0.1, ::1 だけで十分です。
  + allowed_hosts に存在しないネットワークや書式ミス（198.162.30.5/24 など）が1つでも混ざっていると、GQRX はエラーを出さずに 7356 番ポートの待ち受け自体をスキップしてしまいます。

### 5. ブラウザ（HTML）⇔ Python（WebSocket）⇔ GQRX の橋渡し

* 役割：ブラウザの JavaScript からは直接 TCP（7356番）を叩けないため、すでに音声配信で使っていた WebSocket（ws://10.255.255.1:8002）に JSON コマンドを相乗りさせました。
* ポイント：
  + asyncio.open_connection を使うことで、リアルタイム音声のストリーミングを1ミリ秒も途切れさせることなく、裏側で GQRX の周波数（F）と変調モード（M）を瞬時に切り替えられます。

## 再起動したときの起動ルーティン（備忘録）

もし Chromebook や VPS を再起動したときは、以下の順番で立ち上げれば元通り動きます。  
1. Chromebook：vpnup（VPN接続） → gqrx-tunnel（SSHトンネル） → GQRX 起動（UDP音声出力 ON & Remote Control ON）  
2. VPS：screen -S airband → source ~/airband-ws/venv/bin/activate → python server.py（10.255.255.1 は自動復元済み）  
3. スマホ：OpenVPN Connect 接続 → ブラウザで HTML を開いて再生＆周波数切り替え  
一連の構築、本当にお疲れさまでした！  
このシステムをさらに快適にするために、今後もし興味があれば以下のような拡張もできます：
