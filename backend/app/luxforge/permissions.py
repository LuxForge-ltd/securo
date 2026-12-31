"""The permission Securo's API needs, and which realm roles hold it.

Kept free of imports so Securo's Gateway extension and this backend read the same names: the
backend checks with these role defaults, Gateway grants with them.
"""

#: What a caller must hold for Gateway to pass a request on, and for Securo to accept it.
USE = "securo:use"
LABEL = "Use Securo"

#: The realm's roles and the permissions each one adds. Everyone who can sign in to the realm
#: may use Securo; what they may see is decided by Securo's own workspace memberships.
ROLES: dict[str, tuple[str, ...]] = {"owner": (USE,), "admin": (USE,), "member": (USE,)}

#: Realm roles that make the person a Securo administrator (``is_superuser``).
ADMIN_ROLES = frozenset({"owner", "admin"})
