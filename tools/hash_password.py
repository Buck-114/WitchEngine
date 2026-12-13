"""生成调试密码哈希，并可选写回 game/password.py。

用法：
    python tools/hash_password.py                 # 交互输入，打印常量
    python tools/hash_password.py --write         # 交互输入并写回
    python tools/hash_password.py <新密码> --write

密码只保存为 PBKDF2-HMAC-SHA256 加盐哈希，源码里不出现明文。
"""
import argparse
import getpass
import hashlib
import re
import secrets
from pathlib import Path

ITERATIONS = 240_000
CONFIG = Path(__file__).resolve().parent.parent / "game" / "password.py"


# 功能：算一组新的盐与哈希。
def build(password, iterations=ITERATIONS):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations
    ).hex()
    return salt, digest


# 功能：把常量写回 game/password.py。
def write_config(salt, digest, iterations):
    text = CONFIG.read_text(encoding="utf-8")
    text, first = re.subn(
        r'^DEBUG_PASSWORD_SALT = ".*"$',
        f'DEBUG_PASSWORD_SALT = "{salt}"', text, count=1, flags=re.M)
    text, second = re.subn(
        r'^DEBUG_PASSWORD_HASH = "(?:[0-9a-f]*)".*$',
        f'DEBUG_PASSWORD_HASH = "{digest}"', text, count=1, flags=re.M)
    text, third = re.subn(
        r"^DEBUG_PASSWORD_ITERATIONS = \d+$",
        f"DEBUG_PASSWORD_ITERATIONS = {iterations}", text,
        count=1, flags=re.M)
    if not (first and second and third):
        raise SystemExit("password.py 里没找到密码常量，请检查文件格式")
    CONFIG.write_text(text, encoding="utf-8")


# 功能：入口。
def main():
    parser = argparse.ArgumentParser(description="生成调试密码哈希")
    parser.add_argument("password", nargs="?", help="新密码；省略则交互输入")
    parser.add_argument("--write", action="store_true", help="写回 password.py")
    parser.add_argument("--iterations", type=int, default=ITERATIONS)
    args = parser.parse_args()

    password = args.password or getpass.getpass("新密码: ")
    if not password:
        raise SystemExit("密码不能为空")

    salt, digest = build(password, args.iterations)
    print(f'DEBUG_PASSWORD_SALT = "{salt}"')
    print(f'DEBUG_PASSWORD_HASH = "{digest}"')
    print(f"DEBUG_PASSWORD_ITERATIONS = {args.iterations}")
    if args.write:
        write_config(salt, digest, args.iterations)
        print("已写入", CONFIG)
    else:
        print("\n把上面三行粘贴进 game/password.py，或加 --write 自动写入。")


if __name__ == "__main__":
    main()
