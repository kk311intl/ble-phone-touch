# BLE Phone Touch · v1.0.0

[中文](#中文) / [日本語](#日本語) / [English](#english)

## 中文

讓有藍牙的 Linux 主機扮成藍牙觸控螢幕與鍵盤，操作一支已配對的 iPhone 或 Android 手機。手機不必安裝任何東西。

不熟悉程式時，可把儲存庫連結和以下提示詞交給能讀檔、執行指令的 AI：

> 請先讀這個儲存庫的 README 和 ble_phone_touch.py，再帶我在有藍牙的 Linux 主機上使用。這個工具透過 BlueZ 把主機變成藍牙觸控螢幕與鍵盤，操作我自己的手機。我不會寫程式，請解釋每個命令和預期結果，只問尚缺的主機登入方式與手機類型。先檢查 BlueZ 版本，以及還有哪些服務或設備正在用這個藍牙配接器；要改藍牙設定或重啟藍牙服務前，先說明影響並取得我的同意。沿用現有程式，不要重寫。最後帶我完成配對，並用一次點擊確認手機有反應。

- 最多兩指的觸控、英文鍵盤與手機系統按鍵。
- 只接受指定的一支手機；結束時放開手指、斷線並移除服務。
- 從標準輸入讀 JSON，容易接進其他程式。

它只送出操作，不會傳回手機畫面。

### 安裝

需要 Linux、Python 3.8 以上、支援低功耗藍牙的配接器與 root 權限。以 BlueZ 5.82 測試。

請先在 `/etc/bluetooth/main.conf` 的 `[General]` 設定 `ControllerMode = le`，再重新啟動藍牙服務。同時開著傳統藍牙時，手機可能改用它連線而收不到觸控；改成 `le` 後，這個配接器就不能再接藍牙耳機等傳統藍牙設備。

```sh
git clone https://github.com/kk311intl/ble-phone-touch.git
cd ble-phone-touch
sudo apt install bluez python3-dbus python3-gi
sudo python3 ble_phone_touch.py iphone --name "My Touch"
```

在手機的藍牙設定選擇 `My Touch` 並配對。Android 手機請把 `iphone` 換成 `android`。

### 設定與使用

配對完成後會輸出 `{"ev": "ready", "peer": "手機位址"}`。之後用這個位址啟動，手機會自動連回來：

```sh
sudo python3 ble_phone_touch.py iphone --name "My Touch" --peer AA:BB:CC:DD:EE:01
```

出現 `ready` 後，每行輸入一個動作：

```json
{"touch": [[0, 1, 5000, 5000]]}
{"touch": [[0, 0, 5000, 5000]]}
{"touch": []}
{"key": "home"}
{"text": "Hello"}
```

依序是按下、放開、清除所有手指、按主畫面鍵、輸入文字。觸控的四個數字是手指編號（0 或 1）、是否按著、x、y；座標從 0 到 10000，左上角是 0,0。

| 參數 | 用途 |
| --- | --- |
| `iphone`、`android` | 手機類型 |
| `--peer` | 已配對手機的位址；不給時接受新手機配對 |
| `--name` | 手機上看到的名稱，預設 `Phone Touch` |
| `--refuse` | 附近其他已配對手機的位址，連上來就請它斷線，可重複 |

- 共用按鍵：`home`、`enter`、`escape`、`delete`、`forward-delete`、`tab`、`up`、`down`、`left`、`right`、`recent`。
- iPhone 另有 `search`；Android 另有 `back`、`power`、`volume-up`、`volume-down`。
- 輸出事件：`waiting`、`ready`、`battery`（手機有提供電量時）、`ignored`（看不懂的動作）、`error`。
- 配對過兩支以上的手機時，請把其他手機都加進 `--refuse`，否則它們可能搶先連上。
- 文字只支援英文鍵盤上的字元。

### 維護與驗證

按 Ctrl+C 或關閉標準輸入即可正常結束。強制終止後若手機連得上卻沒有反應，請在手機與主機兩邊都移除配對，再重新配對；主機端用 `bluetoothctl remove <位址>`。更新時換成新版的 `ble_phone_touch.py`。`python3 -m unittest discover -s tests` 執行測試，不會使用藍牙。

© 2026 kk311intl，採用 [MIT](LICENSE) 授權。

## 日本語

Bluetooth を搭載した Linux ホストを Bluetooth タッチスクリーン兼キーボードにして、ペアリングした iPhone または Android スマートフォンを操作します。スマートフォン側には何もインストールしません。

プログラミングに慣れていない場合は、リポジトリの URL と次のプロンプトを、ファイルを読みコマンドを実行できる AI に渡してください。

> まずこのリポジトリの README と ble_phone_touch.py を読み、Bluetooth を搭載した Linux ホストでの使い方を案内してください。このツールは BlueZ を使ってホストを Bluetooth タッチスクリーン兼キーボードにし、私自身のスマートフォンを操作します。私はコードを書けないので、各コマンドと期待される結果を説明し、不足しているログイン方法とスマートフォンの種類だけを質問してください。先に BlueZ の版と、この Bluetooth アダプターを使っている他のサービスや機器を確認してください。Bluetooth の設定変更やサービスの再起動の前には、影響を説明して私の同意を得てください。既存のプログラムをそのまま使い、書き直さないでください。最後にペアリングを案内し、1 回のタップで反応を確認してください。

- 2 本指までのタッチ、英字キーボード、スマートフォンのシステムボタン。
- 指定した 1 台だけを受け付け、終了時には指を離し、切断してサービスを取り除きます。
- 標準入力から JSON を読むため、他のプログラムに組み込みやすくなっています。

送るのは操作だけで、スマートフォンの画面は表示しません。

### 導入

Linux、Python 3.8 以降、Bluetooth Low Energy 対応アダプター、root 権限が必要です。BlueZ 5.82 でテストしています。

先に `/etc/bluetooth/main.conf` の `[General]` に `ControllerMode = le` を設定し、Bluetooth サービスを再起動してください。クラシック Bluetooth も有効だと、スマートフォンがそちらで接続してタッチが届かないことがあります。`le` にすると、このアダプターではヘッドホンなどのクラシック Bluetooth 機器を使えなくなります。

```sh
git clone https://github.com/kk311intl/ble-phone-touch.git
cd ble-phone-touch
sudo apt install bluez python3-dbus python3-gi
sudo python3 ble_phone_touch.py iphone --name "My Touch"
```

スマートフォンの Bluetooth 設定で `My Touch` を選び、ペアリングします。Android の場合は `iphone` を `android` に変えてください。

### 設定と利用

ペアリングが終わると `{"ev": "ready", "peer": "スマートフォンのアドレス"}` と出力します。以後はこのアドレスを指定して起動すると、自動で再接続します。

```sh
sudo python3 ble_phone_touch.py iphone --name "My Touch" --peer AA:BB:CC:DD:EE:01
```

`ready` が出たら、1 行に 1 つずつ操作を入力します。

```json
{"touch": [[0, 1, 5000, 5000]]}
{"touch": [[0, 0, 5000, 5000]]}
{"touch": []}
{"key": "home"}
{"text": "Hello"}
```

順に、押す、離す、すべての指を消す、ホームボタン、文字入力です。タッチの 4 つの数字は、指の番号（0 または 1）、押しているか、x、y を表します。座標は 0～10000 で、左上が 0,0 です。

| 引数 | 用途 |
| --- | --- |
| `iphone`、`android` | スマートフォンの種類 |
| `--peer` | ペアリング済みスマートフォンのアドレス。省略すると新しいペアリングを受け付ける |
| `--name` | スマートフォンに表示する名前。初期値は `Phone Touch` |
| `--refuse` | 近くにある他のペアリング済みスマートフォンのアドレス。接続してきたら切断する。複数指定可 |

- 共通のキー：`home`、`enter`、`escape`、`delete`、`forward-delete`、`tab`、`up`、`down`、`left`、`right`、`recent`。
- iPhone では `search`、Android では `back`、`power`、`volume-up`、`volume-down` も使えます。
- 出力イベント：`waiting`、`ready`、`battery`（スマートフォンが残量を提供する場合）、`ignored`（解釈できない操作）、`error`。
- 2 台以上とペアリングしている場合は、他のスマートフォンをすべて `--refuse` に指定してください。指定しないと先に接続されることがあります。
- 入力できるのは英字キーボードの文字だけです。

### 保守と検証

Ctrl+C を押すか標準入力を閉じると正常に終了します。強制終了のあと、接続できても反応しない場合は、スマートフォンとホストの両方でペアリングを削除してやり直してください。ホスト側は `bluetoothctl remove <アドレス>` を使います。更新するときは `ble_phone_touch.py` を新しい版に置き換えます。`python3 -m unittest discover -s tests` でテストを実行します。Bluetooth は使いません。

© 2026 kk311intl、[MIT](LICENSE) ライセンスで公開しています。

## English

Turns a Linux host with Bluetooth into a Bluetooth touchscreen and keyboard for one paired iPhone or Android phone. Nothing is installed on the phone.

If you do not write code, give the repository link and this prompt to an AI that can read files and run commands:

> First read this repository's README and ble_phone_touch.py, then walk me through using it on a Linux host with Bluetooth. It uses BlueZ to turn the host into a Bluetooth touchscreen and keyboard for my own phone. I do not write code, so explain each command and its expected result, and ask only for missing host access and the type of phone. First check the BlueZ version and what else uses this Bluetooth adapter. Before changing Bluetooth settings or restarting the service, explain the effect and get my approval. Use the program as it is, without rewriting it. Finish by guiding me through pairing and checking that the phone reacts to one tap.

- Touch with up to two fingers, an English keyboard and the phone's system buttons.
- Accepts only the one phone you choose. On exit it lifts all fingers, disconnects and removes the service.
- Reads JSON from standard input, so it is easy to use from another program.

It only sends input; it does not show the phone's screen.

### Install

You need Linux, Python 3.8+, an adapter with Bluetooth Low Energy and root access. It is tested with BlueZ 5.82.

First set `ControllerMode = le` under `[General]` in `/etc/bluetooth/main.conf` and restart the Bluetooth service. With classic Bluetooth also on, the phone may connect that way and receive no touches. In `le` mode the adapter can no longer use classic Bluetooth devices such as headphones.

```sh
git clone https://github.com/kk311intl/ble-phone-touch.git
cd ble-phone-touch
sudo apt install bluez python3-dbus python3-gi
sudo python3 ble_phone_touch.py iphone --name "My Touch"
```

Choose `My Touch` in the phone's Bluetooth settings and pair. For an Android phone, use `android` instead of `iphone`.

### Configure and use

After pairing it prints `{"ev": "ready", "peer": "the phone's address"}`. Start it with that address from then on, and the phone reconnects by itself:

```sh
sudo python3 ble_phone_touch.py iphone --name "My Touch" --peer AA:BB:CC:DD:EE:01
```

Once it says `ready`, enter one action per line:

```json
{"touch": [[0, 1, 5000, 5000]]}
{"touch": [[0, 0, 5000, 5000]]}
{"touch": []}
{"key": "home"}
{"text": "Hello"}
```

These press, release, clear all fingers, press the home button and type text. The four touch numbers are the finger (0 or 1), whether it is down, x and y. Coordinates run from 0 to 10000, with 0,0 at the top left.

| Argument | Purpose |
| --- | --- |
| `iphone`, `android` | Type of phone |
| `--peer` | Address of the paired phone; without it, a new phone can pair |
| `--name` | Name shown on the phone, default `Phone Touch` |
| `--refuse` | Address of another paired phone nearby, hung up when it connects; repeatable |

- Common keys: `home`, `enter`, `escape`, `delete`, `forward-delete`, `tab`, `up`, `down`, `left`, `right`, `recent`.
- iPhone also has `search`; Android also has `back`, `power`, `volume-up` and `volume-down`.
- Events: `waiting`, `ready`, `battery` (if the phone offers it), `ignored` (an action it cannot read) and `error`.
- If you have paired more than one phone, pass the others with `--refuse`; otherwise they may connect first.
- Text is limited to characters on an English keyboard.

### Maintain and verify

Press Ctrl+C or close standard input to exit cleanly. If it was killed and the phone then connects without reacting, remove the pairing on both the phone and the host (`bluetoothctl remove <address>`) and pair again. To update, replace `ble_phone_touch.py` with the new version. `python3 -m unittest discover -s tests` runs the tests without using Bluetooth.

© 2026 kk311intl, licensed under [MIT](LICENSE).
