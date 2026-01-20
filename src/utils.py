import logging

from colorama import Fore, Style, init

init(autoreset=True)  # Инициализация colorama


CONFIG_FILE = "config.json"
TOKENS_FILE = "tokens.txt"
TEST_URL = "https://www.google.com"  # URL для проверки прокси
RETRY_REG_EMAIL = 10  # Сколько раз попробовать зарегать временную почту
DELAY_REG_EMAIL = 3  # Задержка после попытки



def setup_logging():
    class ColoredFormatter(logging.Formatter):
        FORMATS = {
            logging.DEBUG: Fore.CYAN
            + "%(asctime)s - %(levelname)s - %(message)s"
            + Style.RESET_ALL,
            logging.INFO: Fore.GREEN
            + "%(asctime)s - %(levelname)s - %(message)s"
            + Style.RESET_ALL,
            logging.WARNING: Fore.YELLOW
            + "%(asctime)s - %(levelname)s - %(message)s"
            + Style.RESET_ALL,
            logging.ERROR: Fore.RED
            + "%(asctime)s - %(levelname)s - %(message)s"
            + Style.RESET_ALL,
            logging.CRITICAL: Fore.RED
            + Style.BRIGHT
            + "%(asctime)s - %(levelname)s - %(message)s"
            + Style.RESET_ALL,
        }

        def format(self, record):
            log_fmt = self.FORMATS.get(record.levelno)
            formatter = logging.Formatter(log_fmt)
            return formatter.format(record)

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(ColoredFormatter())
    logger.addHandler(console_handler)
    return logger


logger = setup_logging()


def parse_activation_link(text: str) -> str:
    """Извлечение ссылки активации из текста письма"""

    import re

    match = re.search(r"https://api-fns\.ru/user\?activate&key=[\w]+", text)
    return match.group(0) if match else None


def parse_token(text: str) -> str:
    """Извлечение токена из текста письма"""

    import re

    match = re.search(
        r"[a-f0-9]{40}", text
    )  # Пример паттерна для 40-символьного hex-токена
    return match.group(0) if match else None


def parse_proxy(proxy_string: str) -> dict:
    """
    Преобразует строку прокси в формат для Camoufox

    Примеры входных данных:
    "NNLP2M:V9A9ZG@91.211.113.169:9573"
    "http://NNLP2M:V9A9ZG@91.211.113.169:9573"
    "123.45.67.89:8080"  # без аутентификации
    """

    # Если уже есть http://, убираем его
    if proxy_string.startswith("http://"):
        proxy_string = proxy_string[7:]  # убираем "http://"
    elif proxy_string.startswith("https://"):
        proxy_string = proxy_string[8:]  # убираем "https://"

    # Разбираем строку
    if "@" in proxy_string:
        # Есть аутентификация
        auth_part, server_part = proxy_string.split("@", 1)
        username, password = auth_part.split(":", 1)

        return {
            "server": f"http://{server_part}",
            "username": username,
            "password": password,
        }
    else:
        # Без аутентификации
        return {"server": f"http://{proxy_string}"}
