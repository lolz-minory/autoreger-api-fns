import asyncio
import logging
import re
from typing import Optional
from utils import TOKENS_FILE
from camoufox.async_api import AsyncCamoufox
from playwright.async_api import BrowserContext, Page
from twocaptcha import TwoCaptcha

from exceptions import ActivationError, CaptchaError, EmailError, TokenExtractionError
from fake_data import FakeData
from mail_handler import AsyncTempMailAccount, TempMailService
from utils import parse_proxy

logger = logging.getLogger(__name__)


async def fill_form_field(page: Page, selector: str, value: str, delay: int = 50):
    element = await page.wait_for_selector(selector, timeout=10000)
    await element.click()  # Фокусируемся на поле
    await element.fill("")  # Очищаем
    await element.type(value, delay=delay)  # Печатаем с задержкой


async def solve_recaptcha(sitekey: str, page_url: str, api_key: str):
    """
    Решает капчу через сервис ruCAPTCHA/2captcha
    Возвращает токен gRecaptchaResponse
    """

    solver = TwoCaptcha(apiKey=api_key)
    try:
        result = solver.recaptcha(
            sitekey=sitekey,
            url=page_url,
            invisible=False,
        )
        captcha_token = result.get("code")
        if captcha_token:
            logger.info("Капча успешно решена")
            return captcha_token
        logger.error("Не удалось получить токен капчи")
        return None
    except Exception as e:
        logger.error(f"Ошибка решения капчи: {e}")
        return None


async def set_recaptcha_token(page: Page, token: str):
    try:
        await page.evaluate(
            """
            (token) => {
                // Вставляем токен в скрытое поле
                const responseField = document.getElementById('g-recaptcha-response');
                if (responseField) {
                    responseField.value = token;
                }
                // Устанвливаем в textarea
                const textarea = document.querySelector('.g-recaptcha-response');
                if (textarea) {
                    textarea.value = token;
                }
                // Вызываем колбэки reCAPTCHA
                if (window.___grecaptcha_cfg && window.___grecaptcha_cfg.count) {
                    const widgetId = Object.keys(window.___grecaptcha_cfg.clients)[0];
                    window.grecaptcha.ready(() => {
                        window.grecaptcha.getResponse(widgetId);
                    });
                }
                console.log('Токен reCAPTCHA установлен');
            }
        """,
            token,
        )
        logger.info("Токен капчи установлен в форму")
        return True
    except Exception as e:
        logger.error(f"Ошибка при установке токена: {e}")
        return False


async def wait_for_activation_email(
    mail_account: AsyncTempMailAccount, max_attempts: int = 20, delay: int = 8
) -> str:
    """Ожидание письма с ссылкой активации"""

    for attempt in range(1, max_attempts + 1):
        messages = await mail_account.get_messages()
        if messages:
            for msg in sorted(messages, key=lambda x: x["createdAt"], reverse=True):
                if "Регистрация на сайте https://api-fns.ru/" in msg.get("subject", ""):
                    message = await mail_account.get_message(msg["id"])
                    if message:
                        text = message.get("text", "")
                        # Ищем ссылку активации
                        match = re.search(
                            r"https://api-fns\.ru/user\?activate&key=[a-f0-9]{32}", text
                        )
                        if match:
                            activation_link = match.group(0)
                            logger.info(f"Найдена ссылка активации: {activation_link}")
                            return activation_link
        logger.warning(f"Письмо активации не найдено, попытка {attempt}/{max_attempts}")
        await asyncio.sleep(delay)
    raise ActivationError("Не удалось найти письмо с ссылкой активации")


async def wait_for_token_email(
    mail_account: AsyncTempMailAccount, max_attempts: int = 10, delay: int = 5
) -> str:
    """Ожидание письма с токеном"""

    for attempt in range(1, max_attempts + 1):
        messages = await mail_account.get_messages()
        if messages:
            for msg in sorted(messages, key=lambda x: x["createdAt"], reverse=True):
                if "Завершение регистрации на сайте https://api-fns.ru/" in msg.get(
                    "subject", ""
                ):
                    message = await mail_account.get_message(msg["id"])
                    if message:
                        text = message.get("text", "")
                        # Ищем токен
                        match = re.search(
                            r"Ваш личный секретный ключ для использования API: ([a-f0-9]{40})",
                            text,
                        )
                        if match:
                            token = match.group(1)
                            logger.info(f"Найден токен: {token}")
                            return token
        logger.warning(f"Письмо с токеном не найдено, попытка {attempt}/{max_attempts}")
        await asyncio.sleep(delay)
    raise TokenExtractionError("Не удалось найти письмо с токеном")


async def register_account(api_key: str, proxy: Optional[str] = None) -> str:
    """Полный процесс регистрации одного аккаунта"""

    # Получаем временный email
    async with TempMailService(proxy=proxy) as mail_service:
        account_data = await mail_service.get_temp_account()
        if not account_data:
            raise EmailError("Не удалось создать временный email")

    email = account_data["email"]
    mail_token = account_data["token"]
    mail_password = account_data["password"]
    mail_account_data = account_data["account_data"]

    async with AsyncTempMailAccount(
        email, mail_password, mail_token, mail_account_data, proxy=proxy
    ) as mail_account:
        # Запускаем браузер
        browser_options = {}
        if proxy:
            browser_options["proxy"] = parse_proxy(proxy)
            browser_options["geoip"] = True
        async with AsyncCamoufox(headless=True, **browser_options) as browser:
            context: BrowserContext = await browser.new_context()
            page: Page = await context.new_page()
            page.set_default_timeout(60000)
            page.set_default_navigation_timeout(60000)

            logger.info(f"Начинаю регистрацию для {email}")
            for attempt in range(1, 4):
                try:
                    await page.goto(
                        "https://api-fns.ru/user?register",
                        wait_until="networkidle",
                        timeout=60000,
                    )
                    # Если дошли сюда страница успешно загружена
                    logger.info("Страница регистрации успешно загружена")
                    break
                except Exception as e:
                    logger.warning(
                        f"Ошибка загрузки страницы регистрации, попытка {attempt}/3: {e}"
                    )
                    if attempt < 3:
                        await asyncio.sleep(5 + attempt * 3)
                    else:
                        logger.error("Исчерпаны попытки загрузки страницы регистрации")
                        raise
            # ждём полной стабилизации сети (на всякий случай)
            try:
                await page.wait_for_load_state("networkidle", timeout=30000)
            except:
                logger.warning(
                    "Дополнительное ожидание networkidle не сработало, продолжаем"
                )

            fio = FakeData.get_fio()
            phone = FakeData.get_phone()
            organization = FakeData.get_organization()
            password = FakeData.get_password()

            # Заполняем поля
            await fill_form_field(page, "#reg_fio", fio)
            await fill_form_field(page, "#reg_phone", phone)
            await fill_form_field(page, "#reg_place", organization)
            await fill_form_field(page, "#reg_email", email)
            await fill_form_field(page, "#reg_pass", password, delay=0)
            await fill_form_field(page, "#reg_pass2", password, delay=0)

            # Чекбокс
            checkbox = await page.wait_for_selector("span.cr", timeout=5000)
            await checkbox.click()
            logger.info("Все поля формы заполнены")

            logger.info("Решаю капчу")
            # Решаем капчу
            sitekey = "6LeRDEQUAAAAAHd7VJNtC9WEpgsJ5I00hAmv_amK"
            page_url = "https://api-fns.ru/user?register"
            captcha_token = await solve_recaptcha(sitekey, page_url, api_key)
            if not captcha_token:
                raise CaptchaError("Не удалось решить капчу")

            await set_recaptcha_token(page, captcha_token)
            await asyncio.sleep(1)
            logger.info("Капча установлена")

            # Отправляем форму
            submit_button = await page.wait_for_selector("#btn_user_register")
            await submit_button.click()
            logger.info("Форма отправлена")
            await asyncio.sleep(1)  # Ждем обработки

            # Ждем письмо активации
            activation_link = await wait_for_activation_email(mail_account)

            # Активируем
            await page.goto(activation_link)
            await page.wait_for_load_state("networkidle")
            logger.info("Аккаунт активирован")
            await asyncio.sleep(1)

            # Ждем письмо с токеном
            token = await wait_for_token_email(mail_account)

            await context.close()

            try:
                with open(TOKENS_FILE, 'a', encoding='utf-8') as f:
                    f.write(f"{token}\n")
                logger.info(f"Токен успешно сохранён в {TOKENS_FILE}: {token}")
            except Exception as e:
                logger.error(f"Ошибка при записи токена в файл: {e}")
    return token
