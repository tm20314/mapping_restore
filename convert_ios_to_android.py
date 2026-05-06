#!/usr/bin/env python3
"""
iOS .mapping バックアップファイルをAndroid互換に変換するスクリプト

修正内容:
  1. 全DBファイルに android_metadata テーブル (locale='ja_JP') を追加
  2. user_version を Android 期待値に設定
     - title.db / area3.db: user_version=1
     - hm_*.db: user_version=2
"""

import zipfile
import io
import sqlite3
import tempfile
import os
import sys
import struct

XOR_KEY = 0x55
HEADER = b'MyAllTracksBackup.v0001:'


def xor_decode(data):
    return bytes(b ^ XOR_KEY for b in data)


def xor_encode(data):
    return bytes(b ^ XOR_KEY for b in data)


def get_target_user_version(filename):
    name = os.path.basename(filename)
    if name in ('title.db', 'area3.db'):
        return 1
    return 2


def patch_sqlite_db(raw_data, filename):
    """XORデコード → SQLite修正 → XORエンコードして返す"""
    decoded = xor_decode(raw_data)

    # SQLiteファイルかどうか確認
    if decoded[:16] != b'SQLite format 3\x00':
        return raw_data  # 非SQLiteファイルはそのまま返す

    # 一時ファイルに書き出してSQLiteで開く
    with tempfile.NamedTemporaryFile(delete=False, suffix='.db') as tmp:
        tmp.write(decoded)
        tmp_path = tmp.name

    try:
        conn = sqlite3.connect(tmp_path)
        cur = conn.cursor()

        # android_metadata テーブルが無ければ追加
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='android_metadata'"
        )
        if cur.fetchone() is None:
            cur.execute(
                "CREATE TABLE android_metadata (locale TEXT)"
            )
            cur.execute(
                "INSERT INTO android_metadata VALUES (?)", ('ja_JP',)
            )

        # user_version を設定
        target_version = get_target_user_version(filename)
        cur.execute(f"PRAGMA user_version = {target_version}")

        conn.commit()
        conn.close()

        with open(tmp_path, 'rb') as f:
            patched = f.read()

        return xor_encode(patched)

    finally:
        os.unlink(tmp_path)


def repack_inner_zip(original_zip_bytes):
    """内側のZIP (myalltracks.backup のZIP部分) を修正して再パック"""
    src = io.BytesIO(original_zip_bytes)
    dst = io.BytesIO()

    with zipfile.ZipFile(src, 'r') as zin, \
         zipfile.ZipFile(dst, 'w', compression=zipfile.ZIP_DEFLATED) as zout:

        for info in zin.infolist():
            raw = zin.read(info.filename)

            if info.filename.endswith('.db') and not info.filename.endswith('-journal'):
                print(f"    パッチ中: {info.filename} ({len(raw):,} bytes)")
                raw = patch_sqlite_db(raw, info.filename)
            else:
                print(f"    スキップ: {info.filename}")

            zout.writestr(info, raw)

    return dst.getvalue()


def convert(input_path, output_path):
    print(f"入力: {input_path}")
    print(f"出力: {output_path}")

    # 外側は純粋なZIP (ヘッダーなし)
    outer_src = io.BytesIO(open(input_path, 'rb').read())
    outer_dst = io.BytesIO()

    with zipfile.ZipFile(outer_src, 'r') as zin, \
         zipfile.ZipFile(outer_dst, 'w', compression=zipfile.ZIP_DEFLATED) as zout:

        for info in zin.infolist():
            print(f"  処理中: {info.filename}")
            raw = zin.read(info.filename)

            if info.filename == 'MyAllTracks/myalltracks.backup':
                # 内側は "MyAllTracksBackup.v0001:" ヘッダー + ZIP
                assert raw[:len(HEADER)] == HEADER, "内部ヘッダーが一致しません"
                inner_zip_bytes = raw[len(HEADER):]
                patched_inner_zip = repack_inner_zip(inner_zip_bytes)
                raw = HEADER + patched_inner_zip

            zout.writestr(info, raw)

    result = outer_dst.getvalue()

    with open(output_path, 'wb') as f:
        f.write(result)

    print(f"\n完了: {len(result):,} bytes -> {output_path}")


if __name__ == '__main__':
    if len(sys.argv) == 3:
        input_file = sys.argv[1]
        output_file = sys.argv[2]
    elif len(sys.argv) == 2:
        input_file = sys.argv[1]
        base, ext = os.path.splitext(input_file)
        output_file = base + '_android' + ext
    else:
        # デフォルト: カレントディレクトリの日付.mappingを変換
        script_dir = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            f for f in os.listdir(script_dir)
            if f.endswith('.mapping') and f != 'android.mapping'
               and not f.endswith('_android.mapping')
        ]
        if not candidates:
            print("変換対象の .mapping ファイルが見つかりません")
            sys.exit(1)
        candidates.sort(reverse=True)
        input_file = os.path.join(script_dir, candidates[0])
        base, ext = os.path.splitext(input_file)
        output_file = base + '_android' + ext

    convert(input_file, output_file)
