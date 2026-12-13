"""调试密码：PBKDF2-HMAC-SHA256 的盐、哈希与校验。

源码里只保存盐、哈希与迭代次数，不出现明文。
改密码：``python tools/hash_password.py --write``。
"""
import hashlib
import hmac

DEBUG_PASSWORD_SALT = "6a09eec1c5f69aa6008a0cd4fda6fe10"
DEBUG_PASSWORD_HASH = (
    "40a668f366f965c43c4b360a58c36311974d0083edc499d97d9a14cf1a928418")
DEBUG_PASSWORD_ITERATIONS = 240000


# 作用：计算 PBKDF2-HMAC-SHA256 密码摘要。
# 输入：password，明文；salt_hex，十六进制盐；iterations，迭代次数。
# 输出：十六进制摘要字符串。
def hash_password(password, salt_hex, iterations):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        iterations,
    ).hex()


# 作用：使用常量时间比较校验调试密码。
# 输入：password，用户输入的明文密码。
# 输出：密码匹配时为 True；空值或无效输入为 False。
def verify_password(password):
    if not password:
        return False
    try:
        digest = hash_password(
            password,
            DEBUG_PASSWORD_SALT,
            DEBUG_PASSWORD_ITERATIONS,
        )
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(digest, DEBUG_PASSWORD_HASH)
