import os
import re
import time
import random
from playwright.sync_api import sync_playwright

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

STOP_WORDS_AFTER_BIO = {"Follow", "Following", "Message", "Edit profile", "Requested"}

def parse_netscape_cookies(file_path):
    cookies = []
    if not os.path.exists(file_path):
        return cookies
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.strip().split("\t")
            if len(parts) < 7:
                continue
            cookie = {
                "domain": parts[0],
                "path": parts[2],
                "secure": parts[3].upper() == "TRUE",
                "name": parts[5],
                "value": parts[6],
            }
            expires = int(parts[4])
            if expires > 0:
                cookie["expires"] = expires
            cookies.append(cookie)
    return cookies


def extract_profile_via_meta(page):
    data = page.evaluate('''() => {
        function metaContent(prop) {
            const el = document.querySelector(`meta[property="${prop}"]`);
            return el ? el.content : null;
        }
        return {
            ogTitle: metaContent('og:title'),
            ogDescription: metaContent('og:description'),
            ogImage: metaContent('og:image'),
        };
    }''')

    result = {"name": None, "avatar_url": data.get("ogImage"),
               "followers": None, "following": None, "posts": None}

    if data.get("ogTitle"):
        match = re.match(r"^(.*?)\s*\(@", data["ogTitle"])
        if match:
            result["name"] = match.group(1).strip()

    desc = data.get("ogDescription") or ""
    for key, pattern in [("followers", r"([\d.,]+[KMB]?)\s+Followers"),
                          ("following", r"([\d.,]+[KMB]?)\s+Following"),
                          ("posts", r"([\d.,]+[KMB]?)\s+Posts")]:
        m = re.search(pattern, desc, re.IGNORECASE)
        if m:
            result[key] = m.group(1)

    return result


def extract_profile_via_header(page, username):
    data = page.evaluate('''(args) => {
        const username = args.username;
        const stopWords = args.stopWords;

        const header = document.querySelector('header');
        if (!header) return null;

        const avatarImg = header.querySelector(`img[alt="${username}'s profile picture"]`)
            || header.querySelector('img[alt$="profile picture"]');
        const avatarUrl = avatarImg ? avatarImg.src : null;

        const lines = header.innerText.split('\\n').map(s => s.trim()).filter(Boolean);

        const statRegex = /^([\\d.,]+[KMBkm]*)\\s+(posts|followers|following)$/i;
        const statIdxList = [];
        const stats = {};

        lines.forEach((line, idx) => {
            const m = line.match(statRegex);
            if (m) {
                statIdxList.push(idx);
                stats[m[2].toLowerCase()] = m[1];
            }
        });

        const firstStatIdx = statIdxList.length > 0 ? statIdxList[0] : -1;
        const lastStatIdx = statIdxList.length > 0 ? statIdxList[statIdxList.length - 1] : -1;

        let fullName = null;
        if (firstStatIdx > 1) {
            fullName = lines.slice(1, firstStatIdx).join(' ');
        }

        let extraLines = [];
        if (lastStatIdx >= 0) {
            for (let i = lastStatIdx + 1; i < lines.length; i++) {
                if (stopWords.includes(lines[i])) break;
                extraLines.push(lines[i]);
            }
        }

        return {
            username: lines[0] || null,
            fullName,
            avatarUrl,
            stats,
            extraLines,
        };
    }''', {"username": username, "stopWords": list(STOP_WORDS_AFTER_BIO)})

    return data


def scrape_instagram_profile_sync(target_url: str, cookie_file: str, proxies: list, tipe: str = "profile", limit_count: int = 50, headless: bool = True):
    cookies = parse_netscape_cookies(cookie_file)
    if not cookies:
        return None, "Failed to load cookies or cookie file not found."

    base_profile_url = target_url.rstrip("/")
    target_username = base_profile_url.split("/")[-1].split("?")[0].lower()

    def run_attempt(use_proxy):
        proxy = random.choice(proxies) if (use_proxy and proxies) else None
        
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=headless,
                    args=["--disable-blink-features=AutomationControlled"]
                )
                
                context_kwargs = {"user_agent": USER_AGENT, "viewport": {"width": 1280, "height": 900}}
                if proxy:
                    context_kwargs["proxy"] = proxy
                
                context = browser.new_context(**context_kwargs)

                context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

                try:
                    context.add_cookies(cookies)
                except Exception as e:
                    browser.close()
                    return None, f"Cookie error: {e}"

                page = context.new_page()

                # Block resource yang tidak perlu agar scraping cepat
                def route_intercept(route):
                    if route.request.resource_type in ["media", "font", "stylesheet"]:
                        route.abort()
                    else:
                        route.continue_()
                page.route("**/*", route_intercept)

                try:
                    if tipe == "profile":
                        page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
                        time.sleep(4)

                        if "accounts/login" in page.url:
                            browser.close()
                            return None, "blocked_or_invalid_cookie"

                        body_text = page.evaluate("() => document.body.innerText || ''")
                        is_private = "This Account is Private" in body_text

                        if "Sorry, this page isn't available" in body_text or "Maaf, halaman ini tidak tersedia" in body_text:
                            browser.close()
                            return None, "not_found"

                        profile_result = {}
                        header_data = extract_profile_via_header(page, target_username)

                        if header_data and header_data.get("stats"):
                            stats = header_data["stats"]
                            extra = header_data.get("extraLines", [])
                            bio_lines, external_link, threads_handle = [], None, None
                            
                            for line in extra:
                                if re.search(r"\.[a-z]{2,}(/|$)", line, re.IGNORECASE) and not external_link:
                                    external_link = line
                                elif external_link and not threads_handle and not bio_lines:
                                    threads_handle = line
                                else:
                                    bio_lines.append(line)

                            profile_result = {
                                "username": header_data.get("username") or target_username,
                                "name": header_data.get("fullName"),
                                "avatar_url": header_data.get("avatarUrl"),
                                "posts": stats.get("posts"),
                                "followers": stats.get("followers"),
                                "following": stats.get("following"),
                                "bio": " ".join(bio_lines) if bio_lines else None,
                                "external_link": external_link,
                                "threads_handle": threads_handle,
                                "is_private": is_private,
                                "source": "dom_header"
                            }
                        else:
                            # Fallback ke meta tags jika DOM berubah
                            meta_profile = extract_profile_via_meta(page)
                            meta_profile["is_private"] = is_private
                            meta_profile["source"] = "meta_fallback"
                            meta_profile["username"] = target_username
                            profile_result = meta_profile

                        result_data = {
                            "url": target_url,
                            "type": tipe,
                            "profile": profile_result
                        }

                        browser.close()
                        return result_data, None

                    else:
                        browser.close()
                        return None, f"Tipe '{tipe}' belum didukung sepenuhnya untuk platform Instagram. (Gunakan 'profile')"

                except Exception as e:
                    browser.close()
                    return None, f"Extraction exception: {str(e)}"
                    
        except Exception as crash_err:
            import traceback
            print("\n" + "="*60)
            print("PLAYWRIGHT CRASH (INSTAGRAM)")
            traceback.print_exc()
            print("="*60 + "\n")
            return None, f"Playwright Crash: {str(crash_err)}"

    profile_data, error = run_attempt(use_proxy=False)
    
    if profile_data is None and error == "blocked_or_invalid_cookie" and proxies:
        profile_data, error = run_attempt(use_proxy=True)

    if profile_data is None:
        return None, error

    return profile_data, None