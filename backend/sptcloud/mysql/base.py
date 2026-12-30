"""The MySQL backend of Django, with a user name and password from AWS Secrets Manager.

Amazon RDS changes the password regularly. When the database rejects the known one, this backend
reads the secret again, so the server does not need a restart.
"""

from functools import lru_cache

from django.db.backends.mysql import base

from sptcloud import secrets

ACCESS_DENIED = 1045


@lru_cache
def credentials(secret_id: str) -> dict:
    secret = secrets.read_secret(secret_id)
    return {"user": secret["username"], "password": secret["password"]}


class DatabaseWrapper(base.DatabaseWrapper):
    def get_connection_params(self):
        return super().get_connection_params() | credentials(self.settings_dict["SECRET_ID"])

    def get_new_connection(self, conn_params):
        try:
            return super().get_new_connection(conn_params)
        except base.Database.OperationalError as error:
            if error.args[0] != ACCESS_DENIED:
                raise
            credentials.cache_clear()
            fresh = credentials(self.settings_dict["SECRET_ID"])
            return super().get_new_connection(conn_params | fresh)
