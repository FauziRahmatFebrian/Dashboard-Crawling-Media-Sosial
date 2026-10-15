import os
import re
import time
import random
import json
from playwright.sync_api import sync_playwright

USER_AGENT_DESKTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

USER_AGENT_MOBILE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
)

STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
window.chrome = { runtime: {} };
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3] });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en', 'id'] });
"""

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
            domain = parts[0]
            if not domain.startswith(".") and "tiktok.com" in domain:
                domain = "." + domain
            cookie = {
                "domain": domain,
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


def scrape_tiktok_profile_sync(
    target_url: str,
    cookie_file: str,
    proxies: list,
    tipe: str = "profile",
    limit_count: int = 50,
    headless: bool = True
):
    """
    Scraper TikTok untuk tipe:
      - 'profile': profil akun (username, nickname, bio, followers, following, likes, avatar, verified)
      - 'posts' / 'post' / 'posting': daftar video/postingan profil atau detail postingan
      - 'post_detail' / 'detail': detail lengkap 1 video postingan TikTok
    """
    cookies = parse_netscape_cookies(cookie_file) if cookie_file else []

    # Clean target URL & identify if it's a single video post URL
    clean_target = target_url.strip().split("?")[0].rstrip("/")
    is_video_url = "/video/" in clean_target

    def run_attempt(use_proxy: bool):
        proxy = random.choice(proxies) if (use_proxy and proxies) else None

        try:
            os.makedirs("/tmp", exist_ok=True)
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=headless,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-web-security",
                    ]
                )

                # Desktop mode dengan cookies sangat optimal untuk membaca feed postingan dan rehydration JSON tanpa captcha.
                # Mobile mode efektif bypass captcha saat tidak ada cookies untuk profil.
                if cookies and tipe in ["posts", "posting", "post"]:
                    use_mobile = False
                elif is_video_url or tipe in ["post_detail", "detail"]:
                    use_mobile = False
                else:
                    use_mobile = True

                context_kwargs = {
                    "user_agent": USER_AGENT_MOBILE if use_mobile else USER_AGENT_DESKTOP,
                    "viewport": {"width": 390, "height": 844} if use_mobile else {"width": 1280, "height": 900},
                    "is_mobile": use_mobile,
                    "locale": "id-ID",
                }
                if proxy:
                    context_kwargs["proxy"] = proxy

                context = browser.new_context(**context_kwargs)
                context.add_init_script(STEALTH_JS)

                if cookies:
                    try:
                        context.add_cookies(cookies)
                    except Exception:
                        pass

                page = context.new_page()

                try:
                    # =========================================================
                    # 1. SINGLE POST DETAIL
                    # =========================================================
                    if is_video_url or tipe in ["post_detail", "detail"]:
                        page.goto(clean_target, wait_until="domcontentloaded", timeout=35000)
                        try:
                            page.wait_for_selector('#__UNIVERSAL_DATA_FOR_REHYDRATION__', timeout=10000)
                        except Exception:
                            pass
                        time.sleep(2)

                        # Buka rehydration JSON
                        raw_data = page.evaluate('''() => {
                            const el = document.getElementById('__UNIVERSAL_DATA_FOR_REHYDRATION__');
                            return el ? el.textContent : null;
                        }''')

                        if raw_data:
                            try:
                                json_data = json.loads(raw_data)
                                video_detail = json_data.get("__DEFAULT_SCOPE__", {}).get("webapp.video-detail", {})
                                item = video_detail.get("itemInfo", {}).get("itemStruct", {})

                                if item and item.get("id"):
                                    author_info = item.get("author", {})
                                    stats_info = item.get("stats", {})
                                    video_info = item.get("video", {})
                                    music_info = item.get("music", {})

                                    result_data = {
                                        "url": clean_target,
                                        "platform": "tiktok",
                                        "type": "post_detail",
                                        "id": item.get("id"),
                                        "desc": item.get("desc"),
                                        "create_time": item.get("createTime"),
                                        "author": {
                                            "username": author_info.get("uniqueId"),
                                            "nickname": author_info.get("nickname"),
                                            "avatar": author_info.get("avatarLarger") or author_info.get("avatarThumb"),
                                            "verified": author_info.get("verified", False),
                                        },
                                        "stats": {
                                            "likes": stats_info.get("diggCount"),
                                            "comments": stats_info.get("commentCount"),
                                            "shares": stats_info.get("shareCount"),
                                            "views": stats_info.get("playCount"),
                                            "bookmarks": stats_info.get("collectCount"),
                                        },
                                        "video": {
                                            "duration": video_info.get("duration"),
                                            "ratio": video_info.get("ratio"),
                                            "cover": video_info.get("cover"),
                                            "dynamic_cover": video_info.get("dynamicCover"),
                                            "format": video_info.get("format"),
                                            "download_addr": video_info.get("downloadAddr"),
                                        },
                                        "music": {
                                            "title": music_info.get("title"),
                                            "author": music_info.get("authorName"),
                                            "duration": music_info.get("duration"),
                                        }
                                    }
                                    browser.close()
                                    return result_data, None
                            except Exception:
                                pass

                        # Fallback DOM evaluation
                        dom_post = page.evaluate('''() => {
                            const desc = document.querySelector('h1[data-e2e="browse-video-desc"], [data-e2e="browse-video-desc"]')?.innerText || null;
                            const author = document.querySelector('span[data-e2e="browse-username"], [data-e2e="browse-username"]')?.innerText || null;
                            const nickname = document.querySelector('span[data-e2e="browser-nickname"], [data-e2e="browser-nickname"]')?.innerText || null;
                            const likes = document.querySelector('strong[data-e2e="like-count"], [data-e2e="like-count"]')?.innerText || null;
                            const comments = document.querySelector('strong[data-e2e="comment-count"], [data-e2e="comment-count"]')?.innerText || null;
                            const shares = document.querySelector('strong[data-e2e="share-count"], [data-e2e="share-count"]')?.innerText || null;
                            const videoCover = document.querySelector('video')?.poster || null;
                            return { desc, author, nickname, likes, comments, shares, videoCover };
                        }''')

                        browser.close()
                        return {
                            "url": clean_target,
                            "platform": "tiktok",
                            "type": "post_detail",
                            "desc": dom_post.get("desc"),
                            "author": {
                                "username": dom_post.get("author"),
                                "nickname": dom_post.get("nickname")
                            },
                            "stats": {
                                "likes": dom_post.get("likes"),
                                "comments": dom_post.get("comments"),
                                "shares": dom_post.get("shares"),
                            },
                            "video": {
                                "cover": dom_post.get("videoCover")
                            }
                        }, None

                    # =========================================================
                    # 2. PROFILE SCRAPING
                    # =========================================================
                    # 2. PROFILE SCRAPING
                    # =========================================================
                    elif tipe == "profile":
                        page.goto(clean_target, wait_until="domcontentloaded", timeout=25000)
                        time.sleep(3)

                        # Buka rehydration JSON jika tersedia
                        raw_data = page.evaluate('''() => {
                            const el = document.getElementById('__UNIVERSAL_DATA_FOR_REHYDRATION__');
                            return el ? el.textContent : null;
                        }''')

                        if raw_data:
                            try:
                                json_data = json.loads(raw_data)
                                u_info = json_data.get("__DEFAULT_SCOPE__", {}).get("webapp.user-detail", {}).get("userInfo", {})
                                u = u_info.get("user", {})
                                s = u_info.get("stats", {})
                                if u and (u.get("uniqueId") or u.get("nickname")):
                                    result = {
                                        "url": clean_target,
                                        "platform": "tiktok",
                                        "type": "profile",
                                        "name": u.get("nickname"),
                                        "username": u.get("uniqueId"),
                                        "bio": u.get("signature"),
                                        "avatar_url": u.get("avatarLarger") or u.get("avatarThumb"),
                                        "following": s.get("followingCount"),
                                        "followers": s.get("followerCount"),
                                        "likes": s.get("heartCount"),
                                        "video_count": s.get("videoCount"),
                                        "verified": u.get("verified", False)
                                    }
                                    browser.close()
                                    return result, None
                            except Exception:
                                pass

                        # Fallback DOM evaluation
                        try:
                            page.keyboard.press("Escape")
                        except Exception:
                            pass

                        prof_data = page.evaluate('''() => {
                            const name = document.querySelector('h1')?.innerText?.trim() || null;
                            const handle = document.querySelector('h2')?.innerText?.trim() || null;
                            const bio = document.querySelector('[data-e2e="user-bio"], div[class*="DivBio"], h2 ~ div')?.innerText?.trim() || null;
                            const avatar = document.querySelector('img[class*="ImgAvatar"], div[data-e2e="user-avatar"] img, img')?.src || null;
                            
                            let following = null, followers = null, likes = null;
                            const countElements = Array.from(document.querySelectorAll('strong[data-e2e*="count"], strong'));
                            if (countElements.length >= 3) {
                                following = countElements[0].innerText.trim();
                                followers = countElements[1].innerText.trim();
                                likes = countElements[2].innerText.trim();
                            }

                            const verified = !!document.querySelector('svg[data-e2e="verified-badge"], [data-e2e="user-title"] svg');

                            return {
                                name,
                                username: handle ? handle.replace('@', '') : null,
                                bio,
                                avatar_url: avatar,
                                following,
                                followers,
                                likes,
                                verified
                            };
                        }''')

                        if not prof_data or (not prof_data.get("username") and not prof_data.get("name")):
                            browser.close()
                            return None, "Akun tidak ditemukan atau dibatasi oleh TikTok."

                        result = {
                            "url": clean_target,
                            "platform": "tiktok",
                            "type": "profile",
                            **prof_data
                        }
                        browser.close()
                        return result, None

                    # =========================================================
                    # 3. POSTS / POSTING LIST
                    # =========================================================
                    elif tipe in ["posts", "posting", "post"]:
                        page.goto(clean_target, wait_until="domcontentloaded", timeout=25000)
                        time.sleep(3.5)

                        # Progressive scroll to trigger items
                        scroll_steps = min(max((limit_count // 3) + 2, 4), 15)
                        for _ in range(scroll_steps):
                            page.keyboard.press("PageDown")
                            time.sleep(1.0)

                        posts = page.evaluate('''() => {
                            const results = [];
                            const seen = new Set();
                            const links = Array.from(document.querySelectorAll('a[href*="/video/"]'));

                            links.forEach(a => {
                                const href = a.href.split('?')[0];
                                if (!seen.has(href)) {
                                    seen.add(href);
                                    const card = a.closest('div[class*="DivItemContainer"], div') || a;
                                    const desc = card.querySelector('img')?.alt || a.title || a.innerText || null;
                                    const thumb = card.querySelector('img')?.src || null;
                                    const views = card.querySelector('[data-e2e*="video-views"], [data-e2e*="view"], strong')?.innerText || null;
                                    results.push({
                                        id: href.split('/video/')[1] || null,
                                        url: href,
                                        desc: desc ? desc.trim() : null,
                                        views: views ? views.trim() : null,
                                        thumbnail: thumb
                                    });
                                }
                            });
                            return results;
                        }''')

                        posts = posts[:limit_count]

                        # Ambil juga nama akun jika ada
                        author_name = page.evaluate('''() => {
                            return document.querySelector('h1')?.innerText?.trim() || null;
                        }''')

                        result = {
                            "url": clean_target,
                            "platform": "tiktok",
                            "type": "posts",
                            "account": author_name,
                            "limit_requested": limit_count,
                            "total_scraped": len(posts),
                            "posts": posts
                        }
                        browser.close()
                        return result, None

                    else:
                        browser.close()
                        return None, f"Tipe '{tipe}' belum didukung untuk TikTok. Tipe didukung: profile, posts, post_detail."

                except Exception as e:
                    browser.close()
                    return None, f"Extraction exception: {str(e)}"

        except Exception as crash_err:
            return None, f"Playwright Crash (TikTok): {str(crash_err)}"

    # Attempt 1: Direct connection
    profile_data, error = run_attempt(use_proxy=False)

    # Attempt 2: Fallback ke proxy jika ada proxy aktif dan terjadi kendala
    if profile_data is None and proxies:
        print("[TikTok Scraper] Direct request hit issue, retrying with proxy fallback...")
        profile_data, error = run_attempt(use_proxy=True)

    if profile_data is None:
        return None, error

    return profile_data, None
