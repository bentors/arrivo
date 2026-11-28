from accounts.models import Membership, Organization, Role, User
from stores.models import Store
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
