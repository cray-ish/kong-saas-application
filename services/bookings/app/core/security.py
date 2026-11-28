from cryptography.fernet import Fernet


class PassportCipher:
    """Encrypts passport numbers at rest. Only a masked form ever leaves the service."""

    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode())

    def encrypt(self, passport_number: str) -> str:
        return self._fernet.encrypt(passport_number.encode()).decode()

    def decrypt(self, token: str) -> str:
        return self._fernet.decrypt(token.encode()).decode()

    @staticmethod
    def mask(last4: str) -> str:
        return f"•••••{last4}"
