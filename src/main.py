import asyncio
import itertools
import json
import logging
import sys
from typing import Optional

import aiohttp
import coloredlogs

from browser_handler import register_account
from exceptions import RegistrationError
from utils import CONFIG_FILE, TOKENS_FILE, TEST_URL


# Настройка логирования с цветами
coloredlogs.install(level="INFO", fmt="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def load_config():
    """Загрузка конфигурации из JSON файла"""
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            config = json.load(f)
        required_keys = ["use_proxy", "proxies", "num_accounts", "captcha_api_key", "semaphore", "max_retries_reg_email", "delay_reg_email"]
        for key in required_keys:
            if key not in config:
                raise ValueError(f"Отсутствует ключ '{key}' в конфиге")
        if config["use_proxy"] and not isinstance(config["proxies"], list):
            raise ValueError("proxies должен быть списком")
        logger.info("Конфигурация успешно загружена")
        return config
    except FileNotFoundError:
        logger.error(f"Файл конфигурации {CONFIG_FILE} не найден")
        sys.exit(1)
    except json.JSONDecodeError:
        logger.error(f"Ошибка парсинга JSON в {CONFIG_FILE}")
        sys.exit(1)
    except ValueError as e:
        logger.error(f"Ошибка в конфигурации: {e}")
        sys.exit(1)


async def check_proxy(proxy: str) -> bool:
    """Проверка работоспособности прокси"""

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(TEST_URL, proxy=proxy, timeout=10) as response:
                if response.status == 200:
                    logger.info(f"Прокси {proxy} работает")
                    return True
                else:
                    logger.warning(f"Прокси {proxy} вернул статус {response.status}")
                    return False
    except Exception as e:
        logger.warning(f"Прокси {proxy} не работает: {e}")
        return False


async def register_multiple(
    num_accounts: int, use_proxy: bool, proxies: list, api_key: str, semaphore_v: int
) -> None:
    tokens = []

    # Ограничиваем до N одновременных регистраций
    semaphore = asyncio.Semaphore(semaphore_v)

    async def sem_task(account_num: int, proxy: str | None):
        async with semaphore:
            return await register_one_with_retry(account_num, proxy, api_key)

    tasks = []

    if use_proxy and proxies:
        proxy_cycle = itertools.cycle(proxies)
        logger.info(f"Ротация прокси включена: {len(proxies)} прокси в пуле")
    else:
        proxy_cycle = itertools.repeat(None)
        logger.info("Прокси отключены")

    for i in range(1, num_accounts + 1):
        proxy = next(proxy_cycle)
        if proxy:
            display_proxy = proxy.split("@")[-1] if "@" in proxy else proxy
            logger.info(f"Аккаунт {i} будет использовать прокси: {display_proxy}")

        # Передаём номер аккаунта и прокси напрямую в обёртку
        tasks.append(sem_task(i, proxy))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    for result in results:
        if isinstance(result, Exception):
            logger.error(f"Ошибка регистрации: {result}")
        elif result:
            tokens.append(result)

    # Сохранение токенов
    with open(TOKENS_FILE, "a", encoding="utf-8") as f:
        for token in tokens:
            f.write(f"{token}\n")

    logger.info(
        f"Успешно получено {len(tokens)} токенов из {num_accounts}. Сохранено в {TOKENS_FILE}"
    )


async def register_one_with_retry(
    account_num: int, proxy: Optional[str], api_key: str, max_retries: int = 3
) -> str:
    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"Регистрация аккаунта {account_num}, попытка {attempt}")
            token = await register_account(api_key, proxy)
            logger.info(
                f"Успешно зарегистрирован аккаунт {account_num}, токен: {token}"
            )
            return token
        except RegistrationError as e:
            logger.warning(f"Ошибка регистрации аккаунта {account_num}: {e}")
            if attempt == max_retries:
                raise
            await asyncio.sleep(5)  # Задержка перед повторной попыткой


def main():
    config = load_config()
    asyncio.run(
        register_multiple(
            config["num_accounts"],
            config["use_proxy"],
            config["proxies"],
            config["captcha_api_key"],
            config["semaphore"],
        )
    )


if __name__ == "__main__":
    main()
