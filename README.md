# Webページ価格・値変化ウォッチャー

指定したWebページの価格・見出しなどの値を定期的に確認し、
前回から変化があったときにCSVへ記録し、必要に応じてSlack / Discordへ通知するPythonスクリプトです。

![price-watcher の実行例：前回から変わった行にだけ [変化] が付く](demo.png)

---

## できること

- `config.yaml` に監視したいページを追加するだけで、Webページ上の値を取得
- CSSセレクタで、価格・在庫表示・見出しなど特定の部分だけを監視
- 前回取得した値と比較し、変化があったかを自動判定
- 取得結果を `history.csv` に履歴として保存
- 値が変わったときだけ、Slack / Discord の Incoming Webhook に通知
- `robots.txt` を自動確認し、取得が禁止されているページをスキップ
- 監視対象ごとのアクセス間隔を `interval_seconds` で調整

---

## 事前に必要なもの

- Python 3
- インターネット接続
- コマンドプロンプト、PowerShell、またはターミナル
- 監視したいWebページのURL
- 取得したい部分のCSSセレクタ
- SlackまたはDiscordに通知したい場合は Incoming Webhook URL（任意）

---

## セットアップ手順

### 手順1：このフォルダを用意する

1. GitHubからこのリポジトリをダウンロード、またはクローンする
2. ターミナルで `price-watcher` フォルダに移動する

```bash
cd price-watcher
```

### 手順2：必要なライブラリをインストールする

以下のコマンドを実行します。

```bash
pip install -r requirements.txt
```

インストールされる主なライブラリは以下です。

- `requests`：Webページを取得するため
- `beautifulsoup4`：HTMLから値を取り出すため
- `PyYAML`：`config.yaml` を読むため

### 手順3：まずはサンプル設定のまま動かす

`config.yaml` には、はじめから学習用公開サイト `books.toscrape.com` のサンプルが入っています。

```yaml
targets:
  - name: "サンプル書籍Aの価格"
    url: "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
    selector: "p.price_color"
```

このサイトはスクレイピング練習用に公開されている学習サイトです。
自分の対象サイトに変更するときは、必ずそのサイトの利用規約と `robots.txt` を確認してください。

### 手順4：自分の監視対象に変更する

`config.yaml` の `targets` を編集します。コードの `watch.py` は触らなくてOKです。

```yaml
targets:
  - name: "自分が分かる名前"
    url: "https://example.com/item"
    selector: ".price"
```

設定する項目は以下の3つです。

| 項目 | 説明 |
|---|---|
| `name` | CSVや通知に表示する名前 |
| `url` | 監視するページのURL |
| `selector` | 取得したい部分のCSSセレクタ |

CSSセレクタは、ブラウザで対象ページを開き、取得したい価格や文字の上で右クリックして「検証」を選ぶと確認しやすいです。

### 手順5：基本設定を確認する

`config.yaml` には、以下の設定があります。

```yaml
interval_seconds: 2
respect_robots: true
history_csv: "history.csv"
```

| 項目 | 説明 |
|---|---|
| `interval_seconds` | 複数ページを取得するときの間隔（秒）。1秒以上を推奨 |
| `respect_robots` | `robots.txt` を確認し、禁止されているページをスキップする設定 |
| `history_csv` | 取得結果を保存するCSVファイル名 |

`respect_robots` は、原則 `true` のまま使ってください。

### 手順6：通知先を設定する（任意）

SlackまたはDiscordに通知したい場合は、Incoming Webhook URLを `config.yaml` に入力します。

```yaml
notify:
  webhook_url: "https://hooks.slack.com/services/..."
```

空欄のままなら通知は送られません。
その場合も、取得結果はCSVに記録されます。

```yaml
notify:
  webhook_url: ""
```

### 手順7：定期実行を設定する

このスクリプト自体は、実行したタイミングで1回チェックします。
毎日・毎時など定期的に動かす場合は、cronまたはWindowsのタスクスケジューラを使います。

#### macOS / Linux の場合（cron）

ターミナルで以下を実行します。

```bash
crontab -e
```

例：毎日9時に実行する場合

```cron
0 9 * * * cd /path/to/price-watcher && python watch.py --quiet
```

例：1時間ごとに実行する場合

```cron
0 * * * * cd /path/to/price-watcher && python watch.py --quiet
```

`/path/to/price-watcher` は、自分の環境のフォルダパスに置き換えてください。

#### Windows の場合（タスクスケジューラ）

1. スタートメニューで「タスク スケジューラ」を開く
2. 「基本タスクの作成」をクリックする
3. 名前を入力する（例：`price-watcher`）
4. 実行タイミングを選ぶ（毎日、毎週など）
5. 操作で「プログラムの開始」を選ぶ
6. プログラムに `python` を指定する
7. 引数に `watch.py --quiet` を指定する
8. 開始場所に `price-watcher` フォルダのパスを指定する

---

## 使い方

### 1回チェックする

```bash
python watch.py
```

取得できた値が画面に表示され、同じフォルダに `history.csv` が作成されます。

### 変化があったときだけ表示する

```bash
python watch.py --quiet
```

cronやタスクスケジューラで定期実行するときは、この形式が向いています。
`--quiet` を付けても、変化があった場合は通知文が表示されます。

### 別の設定ファイルを指定する

```bash
python watch.py --config config.yaml
```

通常は指定しなくても、同じフォルダの `config.yaml` が使われます。

### 出力CSVの見方

`history.csv` には、以下の列で記録されます。

| 列名 | 説明 |
|---|---|
| `timestamp` | 取得した日時 |
| `name` | `config.yaml` の `name` |
| `url` | 監視したURL |
| `value` | CSSセレクタで取得した値 |
| `changed` | 前回から変化したかどうか |

初回取得時は前回値がないため、`changed` は変化扱いになりません。
2回目以降、同じ `name` の前回値と違う場合に変化として扱われます。

### Slack / Discord Webhookの通知設定

`config.yaml` の `notify.webhook_url` に Incoming Webhook URLを入れると、値が変わったときだけ通知されます。

```yaml
notify:
  webhook_url: "https://discord.com/api/webhooks/..."
```

通知内容には、対象名、前回値、今回値、URLが含まれます。
Webhook URLが空欄の場合は通知せず、CSVへの記録のみ行います。

---

## ⚠️ スクレイピングの前に必ず読んでください

Webページの取得は便利ですが、相手のサイトにアクセスする行為です。
自分の用途であっても、以下を必ず確認してください。

- 取得したいサイトの `robots.txt` と利用規約を必ず確認する
- 公開情報のみを対象にする
- ログインが必要なページ、会員限定ページ、有料会員向けページは取得しない
- 短い間隔で何度もアクセスせず、サーバに負荷をかけない
- このツールでは `interval_seconds` でアクセス間隔を制御できます。1秒以上を推奨します
- 取得したデータは、私的な比較・分析に留める
- 取得したデータを無断で再配布・転載しない
- 不安なときは、取得先サイトに問い合わせるか、専門家に相談してください

このREADMEは、法律的・医療的な判断を断定するものではありません。
サイトごとに条件は異なるため、判断に迷う場合は確認を取ってから使ってください。

---

## よくある質問

Q: robots.txtとは？

A: サイト運営者が、検索エンジンやプログラムに対して「どのページを取得してよいか」を示すためのファイルです。このツールは `respect_robots: true` の場合、`robots.txt` を確認し、取得が許可されていないページをスキップします。

Q: アクセス間隔は何秒にすべき？

A: `config.yaml` の `interval_seconds` で設定します。少なくとも1秒以上を推奨します。対象サイトの規約や規模によって適切な間隔は変わるため、迷う場合は長めにしてください。

Q: ログインが必要なページは取れる？

A: このツールは、通常の公開ページを取得する前提です。ログインが必要なページ、会員限定ページ、有料会員向けページの取得には使わないでください。

Q: 取得した値がずれる時は？

A: `selector` が目的の要素と合っていない可能性があります。ブラウザの「検証」で、価格や文字が入っている要素を確認し、CSSセレクタを見直してください。同じクラス名が複数ある場合は、より具体的なセレクタにすると改善することがあります。

Q: 通知が届かない時は？

A: `notify.webhook_url` が空欄ではないか、Webhook URLが正しいかを確認してください。通知は値が変化したときだけ送られます。初回取得時や値が同じ場合は通知されません。

Q: 取得に失敗したページがあると全部止まる？

A: 1件の取得に失敗しても、他の監視対象の処理は続きます。失敗した対象はCSVに記録されません。

Q: CSVファイルを削除しても大丈夫？

A: 削除すると前回値が分からなくなるため、次回実行時は初回扱いになります。初回は変化として扱われないため、通知も送られません。

---

## ファイル構成

```
price-watcher/
├── watch.py          # メインスクリプト
├── config.yaml       # 設定ファイル（ここだけ編集すればOK）
├── test_logic.py     # ロジックテスト
├── requirements.txt  # 必要なPythonライブラリ
└── README.md         # このファイル
```

---

## テスト

ロジック部分のテストは `test_logic.py` にあります。
ネットワークアクセスをモックしているため、外部サイトにアクセスせずに確認できます。

pytestが使える環境では、以下で実行できます。

```bash
python -m pytest test_logic.py -v
```

pytestを使わない場合は、以下でも実行できます。

```bash
python test_logic.py
```

---

## 注意事項

- このツールは、Webページ上の公開情報を個人的に比較・確認するための小さなスクリプトです
- サイトの利用規約や `robots.txt` に反する使い方はしないでください
- CSSセレクタは、対象サイトのHTML変更により急に使えなくなることがあります
- 初回実行時は前回値がないため、変化として通知されません
- Webhook URLは秘密情報です。公開リポジトリに実際のURLを書き込まないでください
- このツールは価格の正確性や通知の到達を保証するものではありません
