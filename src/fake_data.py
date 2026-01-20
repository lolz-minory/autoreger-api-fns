import random
import string

from faker import Faker


class FakeData:
    faker = Faker("ru_RU")

    @classmethod
    def generate_random_string(cls, length=10):
        return "".join(random.choices(string.ascii_letters + string.digits, k=length))

    @classmethod
    def get_fio(cls):
        return f"{cls.faker.last_name()} {cls.faker.first_name()}"

    @classmethod
    def get_phone(cls):
        return cls.faker.phone_number()

    @classmethod
    def get_organization(cls):
        return cls.faker.company()

    @classmethod
    def get_password(
        cls,
        length=12,
        special_chars=True,
        digits=True,
        upper_case=True,
        lower_case=True,
    ):
        return cls.faker.password(
            length=length,
            special_chars=special_chars,
            digits=digits,
            upper_case=upper_case,
            lower_case=lower_case,
        )

    @classmethod
    def get_username(cls):
        return cls.faker.user_name()
