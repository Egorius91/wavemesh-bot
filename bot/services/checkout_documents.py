"""Public checkout document URLs from an explicitly configured Web origin."""
import ipaddress
import re
from urllib.parse import urlsplit


def checkout_document_links(origin):
    # Never infer the public site from the Internal API or log invalid input:
    # a misplaced configuration value could contain credentials.
    if not isinstance(origin, str) or not 1 <= len(origin) <= 2048:
        return ()
    if any(ord(character) <= 32 or ord(character) == 127 for character in origin):
        return ()
    try:
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or parsed.username is not None or parsed.password is not None
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
            return ()
        host = (parsed.hostname or "").encode("idna").decode("ascii").lower()
        port = parsed.port
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            return ()
        labels = host.split(".")
        if (len(labels) < 2 or len(host) > 253 or host.endswith((".localhost", ".local", ".internal"))
                or not any(character.isalpha() for character in labels[-1])
                or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)):
            return ()
    except (ValueError, UnicodeError):
        return ()
    base = "https://" + host + (":" + str(port) if port not in (None, 443) else "")
    return (("Пользовательское соглашение", base + "/legal/user-agreement"),
            ("Политика конфиденциальности", base + "/legal/privacy-policy"))
