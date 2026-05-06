# iOS → Android マッピングバックアップ変換ツール

## このスクリプトは何か？

`convert_ios_to_android.py` は、スマートフォン位置情報ログアプリ「マッピング」のバックアップファイル (`.mapping`) を、**iOS版で作成したものをAndroid版で読み込めるように変換する**スクリプトです。

---

## 引越しできない原因

`.mapping` ファイルは `MyAllTracksBackup.v0001:` というカスタムヘッダーに続くZIPアーカイブで、内部にXOR (キー: `0x55`) で難読化されたSQLiteデータベース群が格納されています。

iOSとAndroidでは、このSQLiteデータベースの作り方に**2つの違い**があり、それがAndroidでの読み込み失敗の原因です。

### 原因1：`user_version` が 0 になっている（最重要）

| | iOS | Android |
|--|-----|---------|
| `hm_*.db` の user_version | **0** | 2 |
| `title.db` / `area3.db` の user_version | **0** | 1 |

AndroidのSQLiteヘルパー (`SQLiteOpenHelper`) はDBを開く際に `user_version` を確認します。`user_version = 0` のDBを見ると「未初期化のDB」と判断し `onCreate()` を実行、すでに存在するテーブルを再作成しようとして **「table already exists」エラー**が発生します。

### 原因2：`android_metadata` テーブルが存在しない

| | iOS | Android |
|--|-----|---------|
| `android_metadata` テーブル | **全DBに無し** | 全DBに存在 |

AndroidのSQLiteフレームワークはカーソルクエリ時にこのテーブルを必要とします。iOSはこのテーブルを作成しないため、Androidがクエリを実行しようとして失敗します。

> **逆方向（Android → iOS）が動く理由**
> iOSはこれらの違いを無視して処理できる実装のため、Androidバックアップは問題なく読み込めます。

---

## 使用方法

### 必要なもの

- Python 3.x（macOS標準搭載）

### 基本的な使い方

スクリプトと `.mapping` ファイルを同じフォルダに置いて実行します。

```bash
python3 convert_ios_to_android.py
```

同じフォルダ内の最新の `.mapping` ファイルを自動検出し、`_android` を付けた名前で変換済みファイルを生成します。

**例：**
```
20260506-223233.mapping  →  20260506-223233_android.mapping
```

### ファイルを指定して実行

```bash
# 入力ファイルのみ指定（出力は自動命名）
python3 convert_ios_to_android.py 20260506-223233.mapping

# 入力・出力ファイルを両方指定
python3 convert_ios_to_android.py 20260506-223233.mapping output.mapping
```

### 変換後の手順

1. 生成された `*_android.mapping` ファイルをAndroidデバイスに転送
2. マッピングアプリでインポート

---

## 変換内容の詳細

スクリプトは以下の処理を行います。

1. `.mapping` (ZIP) を展開
2. 内部の `myalltracks.backup` を展開
3. 各SQLiteデータベース (XORデコード) に対して：
   - `android_metadata` テーブルがなければ作成し `locale = 'ja_JP'` を挿入
   - `PRAGMA user_version` を適切な値に設定
   - XORエンコードして書き戻す
4. 再パックして新しい `.mapping` ファイルを生成
