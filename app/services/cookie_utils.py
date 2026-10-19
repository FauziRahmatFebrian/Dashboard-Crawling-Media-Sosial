import json
import os
from typing import Tuple, List, Dict, Any

def parse_social_cookies(file_path: str, platform: str = "") -> Tuple[List[Dict[str, Any]], bool]:
    """
    Universal Cookie Parser for Playwright:
    Supports both Netscape format (curl/wget TSV) and JSON array format (Cookie-Editor, EditThisCookie, etc).
    Normalizes domain and flags appropriately for the specified platform.
    """
    cookies: List[Dict[str, Any]] = []
    has_auth_indicator = False

    if not file_path or not os.path.exists(file_path):
        return cookies, False

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read().strip()
    except Exception:
        return cookies, False

    if not content:
        return cookies, False

    # Platform default domains
    default_domains = {
        "facebook": ".facebook.com",
        "instagram": ".instagram.com",
        "x": ".x.com",
        "twitter": ".x.com",
        "linkedin": ".linkedin.com",
        "tiktok": ".tiktok.com",
    }
    target_domain = default_domains.get(platform.lower(), "")

    # 1. Try parsing as JSON array
    if (content.startswith("[") and content.endswith("]")) or "{" in content:
        try:
            raw_list = json.loads(content)
            if isinstance(raw_list, dict):
                # In case someone uploaded an object of cookies
                raw_list = [{"name": k, "value": v} for k, v in raw_list.items()]
            
            if isinstance(raw_list, list):
                for item in raw_list:
                    if not isinstance(item, dict):
                        continue
                    name = item.get("name")
                    value = item.get("value")
                    if not name or value is None:
                        continue
                    
                    name_str = str(name).strip()
                    val_str = str(value).strip().strip('"')
                    
                    # Detect auth indicators
                    if name_str in ("li_at", "c_user", "sessionid", "auth_token", "sessionid_ss"):
                        has_auth_indicator = True

                    domain = item.get("domain") or target_domain or ".com"
                    if platform.lower() == "x" and "twitter.com" in domain:
                        domain = ".x.com"

                    cookie: Dict[str, Any] = {
                        "name": name_str,
                        "value": val_str,
                        "domain": domain,
                        "path": str(item.get("path", "/")),
                    }
                    if "secure" in item:
                        cookie["secure"] = bool(item["secure"])
                    else:
                        cookie["secure"] = True

                    if "httpOnly" in item:
                        cookie["httpOnly"] = bool(item["httpOnly"])
                    
                    same_site = item.get("sameSite")
                    if same_site in ("Strict", "Lax", "None"):
                        cookie["sameSite"] = same_site

                    try:
                        exp = item.get("expirationDate") or item.get("expires")
                        if exp:
                            cookie["expires"] = int(float(exp))
                    except (ValueError, TypeError):
                        pass

                    cookies.append(cookie)
                
                if cookies:
                    return cookies, has_auth_indicator
        except Exception:
            pass

    # 2. Try parsing as Netscape / TSV format
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            # Fallback for space separated lines
            parts = [p for p in line.split(" ") if p]
            if len(parts) < 7:
                continue

        domain_str = parts[0].strip()
        path_str = parts[2].strip() or "/"
        secure_bool = parts[3].strip().upper() == "TRUE"
        name_str = parts[5].strip()
        val_str = parts[6].strip().strip('"')

        if not name_str:
            continue

        if name_str in ("li_at", "c_user", "sessionid", "auth_token", "sessionid_ss"):
            has_auth_indicator = True

        if target_domain and target_domain not in domain_str:
            domain_str = target_domain

        if platform.lower() == "x" and "twitter.com" in domain_str:
            domain_str = ".x.com"

        cookie = {
            "domain": domain_str,
            "path": path_str,
            "secure": secure_bool,
            "name": name_str,
            "value": val_str,
        }
        try:
            expires = int(parts[4])
            if expires > 0:
                cookie["expires"] = expires
        except (ValueError, TypeError):
            pass

        cookies.append(cookie)

    return cookies, has_auth_indicator
