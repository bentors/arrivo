import secrets

from accounts.models import Membership, Organization, Role, User
from stores.crypto import encrypt
from stores.models import ApiKey, Store
from tenancy.context import tenant_context


def make_user(email: str = "u@x.com", password: str = "pw") -> User:  # noqa: S107
    return User.objects.create_user(email=email, password=password)


def make_org(name: str = "Org", owner: User | None = None) -> Organization:
    org = Organization.objects.create(name=name)
    if owner is not None:
        Membership.objects.create(user=owner, organization=org, role=Role.OWNER)
    return org


def make_store(org: Organization, name: str = "Loja") -> Store:
    with tenant_context(org.id):
        store: Store = Store.objects.create(organization=org, name=name)
    return store


def make_api_key(store: Store) -> tuple[ApiKey, str]:
    secret = "sk_" + secrets.token_urlsafe(32)
    with tenant_context(store.organization_id):
        key: ApiKey = ApiKey.objects.create(
            organization_id=store.organization_id,
            store=store,
            secret_encrypted=encrypt(secret),
        )
    return key, secret
