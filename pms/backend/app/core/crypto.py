"""数据源凭证的加解密。库里只存密文，带前缀以便和明文区分。"""

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

PREFIX = "enc:v1:"


class SecretKeyError(RuntimeError):
    pass


def _fernet() -> Fernet:
    try:
        return Fernet(get_settings().secret_key.encode())
    except (ValueError, TypeError) as exc:
        raise SecretKeyError(
            "PMS_SECRET_KEY 不是合法的 Fernet 密钥。用下面的命令生成一个：\n"
            '  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        ) from exc


def encrypt(plain: str) -> str:
    return PREFIX + _fernet().encrypt(plain.encode()).decode()


def decrypt(stored: str) -> str:
    if not stored.startswith(PREFIX):
        return stored
    try:
        return _fernet().decrypt(stored[len(PREFIX):].encode()).decode()
    except InvalidToken as exc:
        raise SecretKeyError("无法解密已保存的密钥：PMS_SECRET_KEY 与保存时使用的不一致。") from exc
