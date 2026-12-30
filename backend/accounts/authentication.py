from functools import lru_cache

import jwt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from rest_framework import authentication, exceptions


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=3600, timeout=5)


def verify_cognito_token(token: str) -> dict:
    """Return the claims of a Cognito ID token, or raise a jwt.PyJWTError."""
    cognito = settings.COGNITO
    if not cognito["USER_POOL_ID"] or not cognito["CLIENT_ID"]:
        raise jwt.InvalidTokenError("Cognito is not configured on the server")
    issuer = f"https://cognito-idp.{cognito['REGION']}.amazonaws.com/{cognito['USER_POOL_ID']}"
    key = _jwks_client(f"{issuer}/.well-known/jwks.json").get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token,
        key.key,
        algorithms=["RS256"],
        audience=cognito["CLIENT_ID"],
        issuer=issuer,
        options={"require": ["exp", "sub"]},
    )
    if claims.get("token_use") != "id":
        raise jwt.InvalidTokenError("Expected an ID token")
    return claims


def get_or_create_user(claims: dict):
    """Find the local account of a Cognito user, creating it on the first request."""
    User = get_user_model()
    sub = claims["sub"]
    email = claims.get("email", "")
    user = User.objects.filter(cognito_sub=sub).first()
    if user is None:
        # The email is the preferred username, but an older account may already hold it.
        username = email or sub
        if User.objects.filter(username=username).exists():
            username = sub
        user = User(username=username, cognito_sub=sub, email=email)
        user.full_name = claims.get("name", "")[:100]
        user.set_unusable_password()
        try:
            user.save()
        except IntegrityError:  # another request created it at the same moment
            user = User.objects.get(cognito_sub=sub)
    elif email and user.email != email:
        user.email = email
        user.save(update_fields=["email"])
    return user


class CognitoAuthentication(authentication.BaseAuthentication):
    """Accepts ``Authorization: Bearer <Cognito ID token>``."""

    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        parts = authentication.get_authorization_header(request).split()
        if len(parts) != 2 or parts[0].lower() != b"bearer":
            return None
        try:
            claims = verify_cognito_token(parts[1].decode("ascii"))
        except (jwt.PyJWTError, UnicodeDecodeError) as error:
            raise exceptions.AuthenticationFailed("Sign in again to continue.") from error
        user = get_or_create_user(claims)
        if not user.is_active:
            raise exceptions.AuthenticationFailed("This account is disabled.")
        return user, claims


class DevelopmentAuthentication(authentication.BaseAuthentication):
    """Signs every request in as one local user. settings.py allows it in debug mode only."""

    def authenticate(self, request):
        user, _ = get_user_model().objects.get_or_create(
            username="developer", defaults={"full_name": "Developer"}
        )
        return user, None
