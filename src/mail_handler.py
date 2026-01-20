import asyncio
import logging
from http import HTTPStatus
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import aiohttp

from exceptions import EmailError
from fake_data import FakeData
from utils import RETRY_REG_EMAIL, DELAY_REG_EMAIL

logger = logging.getLogger(__name__)


class TempMailService:
    base_url = "https://api.mail.tm/"
    endpoints = {
        "register": "accounts",
        "get_token": "token",
        "domains": "domains",
    }
    default_domain = "airsworld.net"

    def __init__(self, proxy: Optional[str] = None):
        self.fake_data = FakeData()
        self.session: Optional[aiohttp.ClientSession] = None
        self.proxy = proxy

    async def __aenter__(self):
        await self._init_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def _init_session(self):
        if not self.session or self.session.closed:
            connector = aiohttp.TCPConnector(ssl=False) if not self.proxy else None
            self.session = aiohttp.ClientSession(connector=connector)

    async def _get_random_mail(self) -> str:
        """Генерация случайного email с валидным доменом"""

        await self._init_session()

        url = urljoin(self.base_url, self.endpoints["domains"])

        try:
            async with self.session.get(url, proxy=self.proxy) as response:
                username = self.fake_data.get_username()

                if response.status == HTTPStatus.OK:
                    data = await response.json()
                    domains = data.get("hydra:member")

                    if domains and len(domains) > 0:
                        domain = domains[0].get("domain", "mail.tm")
                        logger.info(f"Используем домен: {domain}")
                        return f"{username}@{domain}"
                # Fallback: используем дефолтный домен
                logger.warning(f"Не удалось получить домены, используем дефолтный {self.default_domain}")
                return f"{username}@{self.default_domain}"
        except Exception as e:
            logger.error(f"Ошибка при получении доменов: {e}, используем дефолтный")
            username = self.fake_data.get_username()
            return f"{username}@{self.default_domain}"

    def _get_random_password(self) -> str:
        return self.fake_data.get_password(
            length=9, special_chars=True, digits=True, upper_case=True, lower_case=True
        )

    async def _register_account(
        self, email: str, password: str
    ) -> Optional[Dict[str, Any]]:
        """Регистрация аккаунта на mail.tm"""

        await self._init_session()
        url = urljoin(self.base_url, self.endpoints["register"])
        json_data = {"address": email, "password": password}

        max_retry = RETRY_REG_EMAIL
        delay = DELAY_REG_EMAIL
        for attemp in range(1, max_retry + 1):
            try:
                async with self.session.post(
                    url, json=json_data, proxy=self.proxy
                ) as response:
                    if response.status == HTTPStatus.CREATED:
                        logger.info(f"Аккаунт {email} успешно зарегистрирован")
                        return json_data
                    if response.status == HTTPStatus.TOO_MANY_REQUESTS:
                        logger.warning(
                            f"429 Too Many Requests при регистрации {email}. "
                            f"Ждём {delay} сек перед попыткой {attemp + 1}/{max_retry}"
                        )
                        await asyncio.sleep(max_retry)
                        continue
                    return None
            except Exception as e:
                logger.error(f"Исключение при регистрации аккаунта {email}: {e}")
                return None

    async def _get_token_from_mail_tm(self, email: str, password: str) -> Optional[str]:
        """Получение токена аутентификации"""

        await self._init_session()
        url = urljoin(self.base_url, self.endpoints["get_token"])
        json_data = {"address": email, "password": password}
        try:
            async with self.session.post(
                url, json=json_data, proxy=self.proxy
            ) as response:
                if response.status == HTTPStatus.OK:
                    data = await response.json()
                    token = data.get("token")
                    logger.info(f"Токен для {email} получен")
                    return token
                return None
        except Exception as e:
            logger.error(f"Исключение при получении токена для {email}: {e}")
            return None

    async def get_temp_account(self) -> Optional[Dict[str, Any]]:
        """
        Полный процесс получения временной почты:
        1. Генерация email и пароля
        2. Регистрация аккаунта
        3. Получение токена
        """

        # Генерация учетных данных
        email = await self._get_random_mail()
        password = self._get_random_password()
        logger.info(f"Приступаю к регистрации временной почты: {email}")
        # Регистрация аккаунта
        account_data = await self._register_account(email, password)
        if not account_data:
            raise EmailError("Не удалось зарегистрировать временный email")
        # Получение токена
        token = await self._get_token_from_mail_tm(email, password)
        if not token:
            raise EmailError("Не удалось получить токен для временного email")
        # Формируем результат
        result = {
            "email": email,
            "password": password,
            "token": token,
            "account_data": account_data,
        }
        logger.info(f"Аккаунт {email} успешно создан и токен получен")
        return result


class AsyncTempMailAccount:
    """Класс для работы с конкретным временным аккаунтом"""

    def __init__(
        self,
        email: str,
        password: str,
        token: str,
        account_data: Dict[str, Any],
        proxy: Optional[str] = None,
    ):
        self.email = email
        self.password = password
        self.token = token
        self.account_data = account_data
        self.base_url = "https://api.mail.tm/"
        self.session: Optional[aiohttp.ClientSession] = None
        self.proxy = proxy

    async def __aenter__(self):
        await self._init_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def _init_session(self):
        if not self.session or self.session.closed:
            connector = aiohttp.TCPConnector(ssl=False) if not self.proxy else None
            self.session = aiohttp.ClientSession(
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json",
                },
                connector=connector,
            )

    async def get_messages(self) -> Optional[List[Dict[str, Any]]]:
        """Получение списка писем"""

        await self._init_session()
        url = urljoin(self.base_url, "messages")
        try:
            async with self.session.get(url, proxy=self.proxy) as response:
                if response.status == HTTPStatus.OK:
                    data = await response.json()
                    messages = data.get("hydra:member")
                    logger.info(f"Получено {len(messages)} писем для {self.email}")
                    return messages
                logger.error(f"Ошибка получения списка писем: статус {response.status}")
                return None
        except Exception as e:
            logger.error(f"Ошибка при получении писем для {self.email}: {e}")
            return None

    async def get_message(self, message_id: str) -> Optional[Dict[str, Any]]:
        """Получение конкретного письма"""

        await self._init_session()
        url = urljoin(self.base_url, f"messages/{message_id}")
        try:
            async with self.session.get(url, proxy=self.proxy) as response:
                if response.status == HTTPStatus.OK:
                    message = await response.json()
                    logger.info(f"Получено письмо {message_id} для {self.email}")
                    return message
                logger.error(
                    f"Ошибка получения письма {message_id}: статус {response.status}"
                )
                return None
        except Exception as e:
            logger.error(
                f"Ошибка при получении письма {message_id} для {self.email}: {e}"
            )
            return None
