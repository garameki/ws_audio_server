# Web Socketによるストリーミンツと文字起こし
## フォルダ構成
```
ws_audio_server/
├── .gitignore                # ここに venv/ を書く（全フォルダに効く）
├── README.md                 # それぞれのセットアップ・起動手順を記載
├── index.html                # ストリーミングを聞くためのhtml（PCではこれを保存したファイルをダブルクリックするだけでいい）
├── fast_stream/              # 爆速ストリーミング専用
│   ├── server.py
│   └── requirements.txt      # websockets など軽量なものだけ記載
└── transcribe_stream/        # 文字起こし＆ストリーミング版
    ├── server.py
    └── requirements.txt      # faster-whisper, websockets などを記載
```
## 説明
```
fast_stream/ .......... ただのストリーミングサーバー(爆速)
transcribe_stream/ .... 文字起こしサーバー（ストリーミングも行う）
```

