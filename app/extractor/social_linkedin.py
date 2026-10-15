import os
import re
import time
import json
import random
from playwright.sync_api import sync_playwright

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

GUEST_HEADERS = {
    "Referer": "https://www.google.com/",
    "referer": "https://www.google.com/",
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "accept-language": "en-US,en;q=0.9,id;q=0.8",
    "sec-ch-ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "cross-site",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
}

BLOCKED_NAMES = {
    "daftar", "sign up", "join linkedin", "bergabung dengan linkedin",
    "linkedin", "log in", "sign in", "sign in to view"
}

def parse_netscape_or_json_cookies(file_path: str):
    cookies = []
    has_li_at = False
    if not file_path or not os.path.exists(file_path):
        return cookies, False

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read().strip()
    except Exception:
        return cookies, False

    # Try parsing as JSON first
    if content.startswith("[") and content.endswith("]"):
        try:
            raw_list = json.loads(content)
            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                name = item.get("name")
                value = item.get("value")
                if not name or value is None:
                    continue
                name_str = str(name).strip()
                val_str = str(value).strip().strip('"')
                if name_str == "li_at" and val_str:
                    has_li_at = True
                cookie = {
                    "name": name_str,
                    "value": val_str,
                    "domain": ".linkedin.com",
                    "path": str(item.get("path", "/")),
                }
                if "secure" in item:
                    cookie["secure"] = bool(item["secure"])
                if "httpOnly" in item:
                    cookie["httpOnly"] = bool(item["httpOnly"])
                if "sameSite" in item and item["sameSite"] in ["Strict", "Lax", "None"]:
                    cookie["sameSite"] = item["sameSite"]
                cookies.append(cookie)
            if cookies:
                return cookies, has_li_at
        except Exception:
            pass

    # Fallback to Netscape format
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        name_str = parts[5].strip()
        val_str = parts[6].strip().strip('"')
        if name_str == "li_at" and val_str:
            has_li_at = True
        cookie = {
            "domain": ".linkedin.com",
            "path": parts[2],
            "secure": parts[3].upper() == "TRUE",
            "name": name_str,
            "value": val_str,
        }
        try:
            expires = int(parts[4])
            if expires > 0:
                cookie["expires"] = expires
        except ValueError:
            pass
        cookies.append(cookie)

    return cookies, has_li_at


def filter_essential_cookies(cookies: list) -> list:
    """Sanitize and return all valid LinkedIn cookies for Playwright."""
    filtered = []
    for c in cookies:
        cookie = dict(c)
        domain = cookie.get("domain", "")
        if "linkedin.com" in domain or not domain:
            cookie["domain"] = ".linkedin.com"
        if cookie.get("sameSite") == "None" and not cookie.get("secure"):
            cookie["secure"] = True
        if cookie.get("name") and cookie.get("value") is not None:
            filtered.append(cookie)
    return filtered


def check_authwall_or_login(page) -> bool:
    url = page.url.lower()
    auth_patterns = [
        "/authwall",
        "/uas/login",
        "/checkpoint/lg/login",
        "/checkpoint/challenge",
        "/checkpoint",
        "/login",
        "/signup",
    ]
    for p in auth_patterns:
        if p in url:
            return True

    try:
        title = (page.title() or "").lower()
        if any(b in title for b in [
            "daftar | linkedin", "sign up", "join linkedin", "log in", 
            "login | linkedin", "masuk | linkedin", "checkpoint", "security verification", "verifikasi"
        ]):
            return True

        body_text = page.evaluate("() => (document.body ? document.body.innerText : '').slice(0, 3000)").lower()
        if any(m in body_text for m in [
            "sign in to view", "sign in to see", "join linkedin to see",
            "masuk untuk melihat", "security check", "verify your identity",
            "verifikasi identitas", "let's do a quick security check",
            "quick security check", "unusual activity detected", "bergabung dengan linkedin"
        ]):
            return True
    except Exception:
        pass

    return False


def check_not_found(page) -> bool:
    try:
        title = (page.title() or "").lower()
        if "page not found" in title or "halaman tidak ditemukan" in title:
            return True
        body_text = page.evaluate("() => document.body ? document.body.innerText : ''").lower()
        not_found_markers = [
            "this profile is not available",
            "this page doesn't exist",
            "page not found",
            "an exact match for",
            "profil ini tidak tersedia",
            "halaman ini tidak ada",
        ]
        for marker in not_found_markers:
            if marker in body_text:
                return True
    except Exception:
        pass
    return False


def extract_linkedin_profile_data(page, base_url: str):
    profile = {
        "url": base_url,
        "name": None,
        "headline": None,
        "location": None,
        "connections": None,
        "followers": None,
        "avatar_url": None,
        "cover_photo_url": None,
        "about": None,
        "experience": [],
        "education": [],
        "skills": [],
        "certifications": [],
        "languages": []
    }

    # Expand any inline "see more" buttons if present
    try:
        page.evaluate('''() => {
            const buttons = document.querySelectorAll(
                'button.inline-show-more-text__button, button[aria-label*="see more" i], button[aria-label*="lihat selengkapnya" i], .pv-profile-section__see-more-inline'
            );
            buttons.forEach(b => {
                try { b.click(); } catch (e) {}
            });
        }''')
    except Exception:
        pass

    # =========================================================================
    # 1. PARSE JSON-LD SCHEMA.ORG (Highly structured, reliable on public pages)
    # =========================================================================
    try:
        ld_data = page.evaluate('''() => {
            const scripts = Array.from(document.querySelectorAll('script[type="application/ld+json"]'));
            for (const s of scripts) {
                try {
                    const parsed = JSON.parse(s.innerText);
                    const items = parsed['@graph'] || [parsed];
                    for (const item of items) {
                        if (item && item['@type'] === 'Person') {
                            return item;
                        }
                    }
                } catch(e) {}
            }
            return null;
        }''')

        if ld_data:
            if ld_data.get("name"):
                profile["name"] = ld_data["name"].strip()
            if ld_data.get("description"):
                profile["about"] = ld_data["description"].strip()
            if ld_data.get("image"):
                img_val = ld_data["image"]
                profile["avatar_url"] = img_val.get("contentUrl") if isinstance(img_val, dict) else str(img_val)
            if ld_data.get("address") and isinstance(ld_data["address"], dict):
                profile["location"] = ld_data["address"].get("addressLocality")
            if ld_data.get("jobTitle"):
                jt = ld_data["jobTitle"]
                profile["headline"] = ", ".join(jt) if isinstance(jt, list) else str(jt)
            if ld_data.get("interactionStatistic"):
                cnt = ld_data["interactionStatistic"].get("userInteractionCount")
                if cnt:
                    profile["followers"] = f"{cnt:,}"

            for w in ld_data.get("worksFor", []):
                if isinstance(w, dict):
                    m = w.get("member") or {}
                    start = m.get("startDate")
                    profile["experience"].append({
                        "title": None,
                        "company": w.get("name"),
                        "duration": f"{start} - Present" if start else None,
                        "location": None,
                        "description": None,
                    })

            for a in ld_data.get("alumniOf", []):
                if isinstance(a, dict):
                    m = a.get("member") or {}
                    s_date = m.get("startDate")
                    e_date = m.get("endDate")
                    d_range = f"{s_date} - {e_date}" if (s_date and e_date) else (str(s_date) if s_date else None)
                    profile["education"].append({
                        "school": a.get("name"),
                        "degree": None,
                        "field_of_study": None,
                        "date_range": d_range,
                    })
    except Exception as e:
        print(f"[LinkedIn Extractor] JSON-LD parse warning: {e}")

    # =========================================================================
    # 2. PARSE DOM (Supports Public Profile Frontend AND Logged-in Profile)
    # =========================================================================
    try:
        dom_data = page.evaluate('''(url) => {
            function textOf(sel, root = document) {
                const el = root.querySelector(sel);
                return el ? el.innerText.trim() : null;
            }

            // Top Card Name
            let name = textOf('h1.top-card-layout__title') ||
                       textOf('h1.top-card__title') ||
                       textOf('section.top-card-layout h1') ||
                       textOf('.pv-text-details__left-panel h1') ||
                       textOf('h1.inline.t-24.v-align-middle.break-words') ||
                       textOf('h1.text-heading-xlarge') ||
                       textOf('section.artdeco-card h1') ||
                       textOf('.pv-top-card--list h1') ||
                       textOf('.pv-top-card h1') ||
                       textOf('main h1');

            // Headline
            let headline = textOf('.top-card-layout__headline') ||
                           textOf('h2.top-card-layout__headline') ||
                           textOf('.pv-text-details__left-panel .text-body-medium') ||
                           textOf('.text-body-medium.break-words') ||
                           textOf('[data-generated-suggestion-target]') ||
                           textOf('div.ph5 .text-body-medium') ||
                           textOf('.pv-top-card .text-body-medium');

            // Location
            let location = textOf('.top-card-layout__first-subline') ||
                           textOf('span.top-card__subline-item') ||
                           textOf('.text-body-small.inline.t-black--light.break-words') ||
                           textOf('span.text-body-small.inline.t-black--light');

            // Avatar URL
            let avatarUrl = null;
            const avatarImg = document.querySelector(
                'img.top-card-layout__entity-image, img.top-card__profile-image, img.pv-top-card-profile-picture__image, img.pv-top-card__photo, img[alt*="profile picture" i]'
            );
            if (avatarImg && avatarImg.src && !avatarImg.src.includes('favicon.ico')) {
                avatarUrl = avatarImg.src;
            }

            // Cover Photo URL
            let coverUrl = null;
            const coverImg = document.querySelector('img.profile-background-image__image, .cover-img, img.top-card-layout__entity-image--cover');
            if (coverImg && coverImg.src) {
                coverUrl = coverImg.src;
            }

            // Followers & Connections
            let followers = null;
            let connections = null;
            document.querySelectorAll('span, li, a, h3').forEach(el => {
                const txt = el.innerText.trim();
                const lower = txt.toLowerCase();
                if (lower.includes('follower') || lower.includes('pengikut')) {
                    if (!followers && (txt.length < 50)) followers = txt;
                } else if (lower.includes('connection') || lower.includes('koneksi')) {
                    if (!connections && (txt.length < 50)) connections = txt;
                }
            });

            // About Section
            let about = null;
            const aboutSection = document.querySelector('section.summary, section#about, div#about');
            if (aboutSection) {
                const aboutTextEl = aboutSection.querySelector(
                    '.core-section-container__content, .inline-show-more-text, .display-flex span[aria-hidden="true"]'
                );
                if (aboutTextEl) {
                    about = aboutTextEl.innerText.trim();
                } else {
                    about = aboutSection.innerText.replace(/^About/i, '').replace(/^Tentang/i, '').trim();
                }
            }

            // Experience
            const experience = [];
            const expSec = document.querySelector('section.experience, section#experience');
            if (expSec) {
                expSec.querySelectorAll('li').forEach(li => {
                    const titleEl = li.querySelector('h3, h4, .experience-item__title, .display-flex.flex-column span[aria-hidden="true"]');
                    const compEl = li.querySelector('h4, h5, .experience-item__subtitle, a');
                    const durEl = li.querySelector('.date-range, .experience-item__duration, time, span.t-black--light');
                    const locEl = li.querySelector('.experience-item__location');
                    const title = titleEl ? titleEl.innerText.trim() : null;
                    const company = compEl ? compEl.innerText.trim() : null;
                    const duration = durEl ? durEl.innerText.trim() : null;
                    const loc = locEl ? locEl.innerText.trim() : null;
                    if (title || company) {
                        experience.push({ title, company, duration, location: loc, description: null });
                    }
                });
            }

            // Education
            const education = [];
            const eduSec = document.querySelector('section.education, section#education');
            if (eduSec) {
                eduSec.querySelectorAll('li').forEach(li => {
                    const schoolEl = li.querySelector('h3, h4, .education__item-heading, span[aria-hidden="true"]');
                    const degEl = li.querySelector('h4, h5, .education__item-degree, p');
                    const dateEl = li.querySelector('.date-range, time, span.t-black--light');
                    const school = schoolEl ? schoolEl.innerText.trim() : null;
                    const degree = degEl ? degEl.innerText.trim() : null;
                    const dateRange = dateEl ? dateEl.innerText.trim() : null;
                    if (school) {
                        education.push({ school, degree, field_of_study: null, date_range: dateRange });
                    }
                });
            }

            return {
                name, headline, location, avatarUrl, coverUrl, followers, connections, about, experience, education
            };
        }''', base_url)

        if not profile["name"] and dom_data.get("name"):
            profile["name"] = dom_data["name"]
        if not profile["headline"] and dom_data.get("headline"):
            profile["headline"] = dom_data["headline"]
        if not profile["location"] and dom_data.get("location"):
            profile["location"] = dom_data["location"]
        if not profile["avatar_url"] and dom_data.get("avatarUrl"):
            profile["avatar_url"] = dom_data["avatarUrl"]
        if not profile["cover_photo_url"] and dom_data.get("coverUrl"):
            profile["cover_photo_url"] = dom_data["coverUrl"]
        if not profile["followers"] and dom_data.get("followers"):
            profile["followers"] = dom_data["followers"]
        if not profile["connections"] and dom_data.get("connections"):
            profile["connections"] = dom_data["connections"]
        if not profile["about"] and dom_data.get("about"):
            profile["about"] = dom_data["about"]
        if not profile["experience"] and dom_data.get("experience"):
            profile["experience"] = dom_data["experience"]
        if not profile["education"] and dom_data.get("education"):
            profile["education"] = dom_data["education"]

    except Exception as e:
        print(f"[LinkedIn Extractor] DOM parse warning: {e}")

    # =========================================================================
    # 3. OPEN GRAPH / META TAG FALLBACKS
    # =========================================================================
    try:
        meta_data = page.evaluate('''() => {
            function metaVal(prop) {
                const el = document.querySelector(`meta[property="${prop}"], meta[name="${prop}"]`);
                return el ? el.content : null;
            }
            return {
                ogTitle: metaVal('og:title'),
                ogDesc: metaVal('og:description'),
                ogImage: metaVal('og:image'),
                firstName: metaVal('profile:first_name'),
                lastName: metaVal('profile:last_name'),
            };
        }''')

        if not profile["name"]:
            if meta_data.get("firstName") and meta_data.get("lastName"):
                profile["name"] = f"{meta_data['firstName']} {meta_data['lastName']}".strip()
            elif meta_data.get("ogTitle"):
                raw_t = meta_data["ogTitle"].split(" - ")[0].split(" | ")[0].strip()
                if raw_t.lower() not in BLOCKED_NAMES:
                    profile["name"] = raw_t

        if not profile["avatar_url"] and meta_data.get("ogImage"):
            if "favicon.ico" not in meta_data["ogImage"]:
                profile["avatar_url"] = meta_data["ogImage"]

        if not profile["headline"] and meta_data.get("ogDesc"):
            desc_parts = [p.strip() for p in meta_data["ogDesc"].split("·") if p.strip()]
            if desc_parts:
                profile["headline"] = desc_parts[0]
    except Exception:
        pass

    # =========================================================================
    # 4. CLEANUP & VALIDATION
    # =========================================================================
    if profile.get("name") and profile["name"].lower().strip() in BLOCKED_NAMES:
        profile["name"] = None

    if profile.get("avatar_url") and "favicon.ico" in profile["avatar_url"]:
        profile["avatar_url"] = None

    return profile


def extract_linkedin_posts_data(page, limit_count: int = 50):
    extracted_posts = []
    seen_keys = set()
    scroll_count = 0
    max_scrolls = min(max(5, limit_count // 2), 40)
    stale_rounds = 0

    while len(extracted_posts) < limit_count and scroll_count < max_scrolls:
        try:
            page.evaluate('''() => {
                document.querySelectorAll(
                    'button.inline-show-more-text__button, button[aria-label*="see more" i]'
                ).forEach(b => {
                    try { b.click(); } catch(e) {}
                });
            }''')
        except Exception:
            pass

        posts_batch = page.evaluate('''() => {
            const posts = [];
            const containers = document.querySelectorAll(
                'div.feed-shared-update-v2, div[data-urn*="activity"], div.occludable-update, article.update-v2'
            );

            containers.forEach(card => {
                const textEl = card.querySelector(
                    '.feed-shared-update-v2__description, .feed-shared-inline-show-more-text, .update-components-text'
                );
                const text = textEl ? textEl.innerText.trim() : null;

                const authorEl = card.querySelector('.update-components-actor__name, .feed-shared-actor__name');
                const author = authorEl ? authorEl.innerText.trim() : null;

                const authorLinkEl = card.querySelector('a.update-components-actor__container-link, a.app-aware-link');
                const authorUrl = authorLinkEl ? authorLinkEl.href : null;

                const timeEl = card.querySelector(
                    '.update-components-actor__sub-description, .feed-shared-actor__sub-description'
                );
                const timeStr = timeEl ? timeEl.innerText.split('•')[0].trim() : null;

                const reactionsEl = card.querySelector(
                    '.social-details-social-counts__reactions-count, .social-details-social-counts__social-counts-container button'
                );
                const reactions = reactionsEl ? reactionsEl.innerText.trim() : "0";

                const commentsEl = card.querySelector('button[aria-label*="comment" i], button[aria-label*="komentar" i]');
                const comments = commentsEl ? commentsEl.innerText.trim() : "0";

                const repostsEl = card.querySelector('button[aria-label*="repost" i]');
                const reposts = repostsEl ? repostsEl.innerText.trim() : "0";

                const images = [];
                card.querySelectorAll('.feed-shared-image__image, .update-components-image__image').forEach(img => {
                    if (img.src && !images.includes(img.src)) images.push(img.src);
                });

                let permalink = null;
                const urnAttr = card.getAttribute('data-urn') || card.getAttribute('data-id');
                if (urnAttr && urnAttr.includes('activity:')) {
                    const actId = urnAttr.split('activity:')[1].split(',')[0].split('&')[0];
                    permalink = `https://www.linkedin.com/feed/update/urn:li:activity:${actId}/`;
                }

                if (text || images.length > 0) {
                    posts.push({
                        author, author_url: authorUrl, time: timeStr, text,
                        reactions, comments, reposts, images, permalink
                    });
                }
            });

            return posts;
        }''')

        new_count = 0
        for p in posts_batch:
            if len(extracted_posts) >= limit_count:
                break
            key = p.get("permalink") or (p.get("text") or "")[:80]
            if key and key not in seen_keys:
                seen_keys.add(key)
                extracted_posts.append(p)
                new_count += 1

        if new_count == 0:
            stale_rounds += 1
            if stale_rounds >= 3:
                break
        else:
            stale_rounds = 0

        page.keyboard.press("End")
        time.sleep(random.uniform(2.0, 3.5))
        scroll_count += 1

    return extracted_posts[:limit_count]


LINKEDIN_TYPE_MAP = {
    "profile": "profile",
    "posting": "all",
    "posts": "all",
    "post": "all",
    "activity": "all",
    "all": "all",
    "komentar": "comments",
    "comments": "comments",
    "comment": "comments",
    "video": "videos",
    "videos": "videos",
    "gambar": "images",
    "images": "images",
    "image": "images",
    "photos": "images",
    "article": "articles",
    "articles": "articles",
    "artikel": "articles",
    "newslater": "newsletter",
    "newsletter": "newsletter",
    "newsletters": "newsletter",
    "dokument": "documents",
    "documents": "documents",
    "document": "documents",
    "dokumen": "documents",
    "reaction": "reactions",
    "reactions": "reactions",
    "reaksi": "reactions",
}


def extract_guest_articles(page, limit_count: int = 50):
    articles = page.evaluate('''(limit) => {
        const results = [];
        const sec = document.querySelector('section.articles, section#articles');
        if (!sec) return results;
        const cards = sec.querySelectorAll('li.slide-list__item, div.base-main-card, li:has(a[href*="/pulse/"])');
        const seenLinks = new Set();
        cards.forEach(c => {
            if (results.length >= limit) return;
            const linkEl = c.querySelector('a[href*="/pulse/"], a.base-card__full-link, a');
            const link = linkEl ? linkEl.href.split('?')[0] : null;
            if (link && seenLinks.has(link)) return;
            if (link) seenLinks.add(link);

            const titleEl = c.querySelector('h3, .base-main-card__title, .base-card__title');
            const title = titleEl ? titleEl.innerText.trim() : null;

            const timeEl = c.querySelector('time, .base-main-card__metadata, .base-card__metadata');
            const time = timeEl ? timeEl.innerText.trim() : null;

            const descEl = c.querySelector('p, .base-main-card__subtitle, .base-card__subtitle');
            const desc = descEl ? descEl.innerText.trim() : null;

            const imgEl = c.querySelector('img');
            const img = imgEl ? (imgEl.src || imgEl.getAttribute('data-delayed-url') || '') : null;

            if (title || link) {
                results.push({
                    title,
                    link,
                    time,
                    description: desc,
                    image: (img && img.startsWith('http')) ? img : null
                });
            }
        });
        return results;
    }''', limit_count)
    return articles


def extract_guest_comments(page, limit_count: int = 50):
    try:
        page.evaluate('''() => {
            const btns = document.querySelectorAll('button[role="tab"], button, [role="tab"]');
            for (const b of btns) {
                const txt = b.innerText.trim().toLowerCase();
                if (txt === 'comments' || txt === 'komentar') {
                    b.click();
                    break;
                }
            }
        }''')
        time.sleep(1.5)
    except Exception:
        pass

    return page.evaluate('''(limit) => {
        const results = [];
        const panels = document.querySelectorAll('[role="tabpanel"]');
        const panel = panels.length >= 2 ? panels[1] : document.querySelector('#activities-tab_tab-panel_1');
        if (!panel) return results;

        const cards = panel.querySelectorAll('.comment, div[class*="comment"], div.flex-col > div, li.slide-list__item, li');
        const seenKeys = new Set();

        cards.forEach(c => {
            if (results.length >= limit) return;
            const linkEl = c.querySelector('a[href*="/posts/"], a[href*="activity-"], a');
            const link = (linkEl && !linkEl.href.includes('login') && !linkEl.href.includes('signup')) ? linkEl.href.split('?')[0] : null;

            const headerEl = c.querySelector('div.text-color-text-low-emphasis > span:first-child, div[class*="text-color-text-low-emphasis"] > span:first-child, .font-bold, header');
            const action = headerEl ? headerEl.innerText.trim() : null;

            const timeEl = c.querySelector('span[class*="middot"], [class*="metadata"], time');
            const timeStr = timeEl ? timeEl.innerText.trim() : null;

            const textEl = c.querySelector('div.text-color-text, [class*="comment-body"], p');
            const text = textEl ? textEl.innerText.trim() : null;

            const key = link || text;
            if (key && !seenKeys.has(key)) {
                seenKeys.add(key);
                results.push({
                    action,
                    time: timeStr,
                    text: text || (c.innerText.trim().slice(0, 300) || null),
                    link
                });
            }
        });
        return results;
    }''', limit_count)


def extract_guest_reactions(page, limit_count: int = 50):
    try:
        page.evaluate('''() => {
            const btns = document.querySelectorAll('button[role="tab"], button, [role="tab"]');
            for (const b of btns) {
                const txt = b.innerText.trim().toLowerCase();
                if (txt === 'reactions' || txt === 'reaksi') {
                    b.click();
                    break;
                }
            }
        }''')
        time.sleep(1.5)
    except Exception:
        pass

    return page.evaluate('''(limit) => {
        const results = [];
        const panels = document.querySelectorAll('[role="tabpanel"]');
        const panel = panels.length >= 3 ? panels[2] : document.querySelector('#activities-tab_tab-panel_2');
        if (!panel) return results;

        const cards = panel.querySelectorAll('li.slide-list__item, div.profile-activity-card, li');
        const seenLinks = new Set();

        cards.forEach(c => {
            if (results.length >= limit) return;
            const fullLink = c.querySelector('a[href*="/posts/"], a[href*="activity-"]');
            const link = fullLink ? fullLink.href.split('?')[0] : null;

            const actionEl = c.querySelector('.face-pile + div, div:has(> span.font-bold), .profile-activity-card header, [class*="face-pile"] + div');
            const action = actionEl ? actionEl.innerText.trim().replace(/\\s+/g, ' ') : null;

            const authorEl = c.querySelector('.publisher-author-card, .base-main-card__title, .profile-activity-original-author, [class*="author"]');
            const author = authorEl ? authorEl.innerText.split('\\n')[0].trim() : null;

            const timeEl = c.querySelector('.base-main-card__metadata, time, [class*="metadata"]');
            const timeStr = timeEl ? timeEl.innerText.trim() : null;

            const textEl = c.querySelector('.see-more-text, .attributed-text-segment-list__container, .update-components-text, p');
            const text = textEl ? textEl.innerText.trim() : null;

            const key = link || (text ? text.slice(0, 80) : null);
            if (key && !seenLinks.has(key)) {
                seenLinks.add(key);
                results.push({
                    action,
                    author,
                    time: timeStr,
                    text,
                    link
                });
            }
        });
        return results;
    }''', limit_count)


def extract_guest_activities(page, base_url: str, limit_count: int = 50):
    posts = page.evaluate('''(limit) => {
        const results = [];
        const actSec = document.querySelector('section.activities, section#activities, [data-section="posts"], [data-section="recent_activity"]')
                    || document.querySelector('section.articles, section#articles');
        if (!actSec) return results;

        const cards = actSec.querySelectorAll('li.slide-list__item, div.profile-activity-card, li:has(a[href*="/posts/"]), li:has(a[href*="activity-"])');
        const seenUrls = new Set();

        cards.forEach(card => {
            if (results.length >= limit) return;

            // Permalink
            let permalink = null;
            const directLink = card.querySelector('a[href*="/posts/"]:not([href*="login"]):not([href*="signup"])');
            if (directLink) {
                permalink = directLink.href.split('?')[0];
            } else {
                const anyLink = card.querySelector('a[href*="session_redirect"]');
                if (anyLink && anyLink.href.includes('%2Fposts%2F')) {
                    try {
                        const decoded = decodeURIComponent(anyLink.href);
                        const match = decoded.match(/https?:\\/\\/[^\\s&"']+\\/posts\\/[^\\s&"'?]+/);
                        if (match) permalink = match[0];
                    } catch(e) {}
                }
            }

            if (permalink && seenUrls.has(permalink)) return;
            if (permalink) seenUrls.add(permalink);

            // Author
            const authorEl = card.querySelector('.publisher-author-card, .profile-activity-original-author, .base-main-card__title');
            let author = null;
            if (authorEl) {
                const srOnly = authorEl.querySelector('.sr-only');
                author = srOnly ? srOnly.innerText.trim() : authorEl.innerText.split('\\n')[0].trim();
            }

            // Time
            const timeEl = card.querySelector('.base-main-card__metadata, time');
            const timeStr = timeEl ? timeEl.innerText.trim() : null;

            // Text content
            const textEl = card.querySelector('.see-more-text, .attributed-text-segment-list__container, .update-components-text, p');
            const text = textEl ? textEl.innerText.trim() : null;

            // Reactions & Comments
            let reactions = "0";
            let comments = "0";
            const cardText = card.innerText || "";
            const mComm = cardText.match(/([0-9.,]+)\\s+(?:Comments?|Komentar)/i);
            if (mComm) {
                comments = mComm[1];
            }
            card.querySelectorAll('span, button, div').forEach(el => {
                const txt = el.innerText.trim();
                if (/^[0-9.,]+[KMB]?$/.test(txt) && txt !== timeStr && txt.length <= 10) {
                    if (reactions === "0") reactions = txt;
                }
            });

            // Media detections
            const hasVideo = card.querySelector('video, .video-player, [data-is-video], .vjs-poster, iframe[src*="video"], .activity-video-play, [class*="video-play"], [class*="video"], img[src*="videocover"], [data-test-id*="video"]') !== null;
            const hasDocument = card.querySelector('.feed-shared-document, [data-document-urn], .document-container, [class*="document"], [class*="pdf"], [class*="slide"], [data-test-id*="document"], iframe[title*="doc" i], iframe[title*="dokumen" i], a[href*="/document/"]') !== null;

            // Images (only post media images)
            const images = [];
            card.querySelectorAll('img').forEach(img => {
                const src = img.src || img.getAttribute('data-delayed-url') || '';
                if (src.includes('licdn.com/dms/image') && !src.includes('profile-displayphoto') && !images.includes(src)) {
                    images.push(src);
                }
            });

            if (permalink || text) {
                results.push({
                    author,
                    time: timeStr,
                    text,
                    reactions,
                    comments,
                    images,
                    has_video: hasVideo,
                    has_document: hasDocument,
                    permalink
                });
            }
        });
        return results;
    }''', limit_count)
    return posts


def scrape_linkedin_profile_sync(
    target_url: str,
    cookie_file: str,
    proxies: list,
    tipe: str = "profile",
    limit_count: int = 50,
    headless: bool = True
):
    # Detect if user provided a direct recent-activity URL
    m_sub = re.search(r"/recent-activity/([^/?#]+)", target_url)
    if m_sub:
        url_subpath = m_sub.group(1).lower()
        if tipe in ["profile", "activity", "posts", "all"] or not tipe:
            tipe = url_subpath

    base_match = re.match(r"^(https?://(?:www\.)?linkedin\.com/(?:in|company)/[^/?#]+)", target_url)
    if base_match:
        base_profile_url = base_match.group(1).rstrip("/")
    else:
        base_profile_url = re.sub(r"/recent-activity(/.*)?/?$", "", target_url).rstrip("/")

    canonical_subpath = LINKEDIN_TYPE_MAP.get(tipe.lower(), "all") if tipe.lower() != "profile" else None
    activity_url = f"{base_profile_url}/recent-activity/{canonical_subpath}/" if canonical_subpath else base_profile_url

    cookies, has_li_at = parse_netscape_or_json_cookies(cookie_file)
    essential_cookies = filter_essential_cookies(cookies)

    def run_browser_session(mode: str, use_proxy: bool):
        proxy = random.choice(proxies) if (use_proxy and proxies) else None

        try:
            os.makedirs("/tmp", exist_ok=True)
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=headless,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                    ]
                )

                context_kwargs = {
                    "user_agent": USER_AGENT,
                    "viewport": {"width": 1280, "height": 900},
                    "locale": "en-US",
                }
                if proxy:
                    context_kwargs["proxy"] = proxy

                # In stealth guest mode, inject Google referer and modern browser headers
                if mode == "guest":
                    context_kwargs["extra_http_headers"] = GUEST_HEADERS

                context = browser.new_context(**context_kwargs)
                context.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                    window.chrome = { runtime: {} };
                    Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en', 'id'] });
                    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                """)

                # Inject cookies (works for both logged in sessions and guest recognition)
                if essential_cookies:
                    try:
                        context.add_cookies(essential_cookies)
                    except Exception as ce:
                        print(f"[LinkedIn Scraper] Cookie add warning: {ce}")

                page = context.new_page()

                try:
                    if tipe.lower() == "profile":
                        page.goto(base_profile_url, wait_until="domcontentloaded", timeout=25000)
                        try:
                            page.wait_for_selector(
                                'h1, .top-card-layout__title, .text-heading-xlarge, .pv-top-card, .authwall-join-form, #checkpoint_header',
                                timeout=8000
                            )
                        except Exception:
                            pass
                        time.sleep(1.5)

                        if check_authwall_or_login(page):
                            browser.close()
                            return None, "authwall"

                        if check_not_found(page):
                            browser.close()
                            return None, "not_found"

                        # Scroll down slightly so lazy-loaded elements render
                        for _ in range(3):
                            page.keyboard.press("PageDown")
                            time.sleep(0.4)

                        profile_data = extract_linkedin_profile_data(page, base_profile_url)
                        browser.close()

                        if not profile_data.get("name") and not profile_data.get("headline"):
                            return None, "no_data_parsed"

                        return profile_data, None

                    else:
                        items = []
                        if mode == "logged_in":
                            page.goto(activity_url, wait_until="domcontentloaded", timeout=25000)
                            time.sleep(3)

                            if check_authwall_or_login(page):
                                browser.close()
                                return None, "authwall"

                            if check_not_found(page):
                                browser.close()
                                return None, "not_found"

                            items = extract_linkedin_posts_data(page, limit_count=limit_count)
                        else:
                            # In guest mode, public profiles display activities/articles sections
                            page.goto(base_profile_url, wait_until="domcontentloaded", timeout=25000)
                            time.sleep(2.5)

                            if check_authwall_or_login(page):
                                browser.close()
                                return None, "authwall"

                            if check_not_found(page):
                                browser.close()
                                return None, "not_found"

                            for _ in range(4):
                                page.keyboard.press("PageDown")
                                time.sleep(0.4)

                            if canonical_subpath == "articles":
                                items = extract_guest_articles(page, limit_count=limit_count)
                                if not items:
                                    all_p = extract_guest_activities(page, base_profile_url, limit_count=limit_count * 2)
                                    items = [p for p in all_p if "/pulse/" in (p.get("permalink") or "") or "article" in (p.get("text") or "").lower()][:limit_count]
                            elif canonical_subpath == "newsletter":
                                all_art = extract_guest_articles(page, limit_count=limit_count)
                                items = [a for a in all_art if "newsletter" in (a.get("title") or "").lower() or "newsletter" in (a.get("description") or "").lower()]
                                if not items:
                                    items = all_art[:limit_count]
                            elif canonical_subpath == "comments":
                                items = extract_guest_comments(page, limit_count=limit_count)
                                if not items:
                                    try:
                                        page.goto(activity_url, wait_until="domcontentloaded", timeout=15000)
                                        time.sleep(2)
                                        if not check_authwall_or_login(page):
                                            items = extract_linkedin_posts_data(page, limit_count=limit_count)
                                    except Exception:
                                        pass
                            elif canonical_subpath == "reactions":
                                items = extract_guest_reactions(page, limit_count=limit_count)
                            elif canonical_subpath == "images":
                                all_p = extract_guest_activities(page, base_profile_url, limit_count=limit_count * 2)
                                items = [p for p in all_p if p.get("images") and len(p["images"]) > 0][:limit_count]
                            elif canonical_subpath == "videos":
                                all_p = extract_guest_activities(page, base_profile_url, limit_count=limit_count * 3)
                                items = [p for p in all_p if p.get("has_video") or "video" in (p.get("text") or "").lower()][:limit_count]
                                if not items:
                                    try:
                                        page.goto(activity_url, wait_until="domcontentloaded", timeout=15000)
                                        time.sleep(2)
                                        if not check_authwall_or_login(page):
                                            items = extract_linkedin_posts_data(page, limit_count=limit_count)
                                    except Exception:
                                        pass
                            elif canonical_subpath == "documents":
                                all_p = extract_guest_activities(page, base_profile_url, limit_count=limit_count * 3)
                                items = [p for p in all_p if p.get("has_document") or "slide" in (p.get("text") or "").lower() or "pdf" in (p.get("text") or "").lower()][:limit_count]
                                if not items:
                                    try:
                                        page.goto(activity_url, wait_until="domcontentloaded", timeout=15000)
                                        time.sleep(2)
                                        if not check_authwall_or_login(page):
                                            items = extract_linkedin_posts_data(page, limit_count=limit_count)
                                    except Exception:
                                        pass
                            else:
                                items = extract_guest_activities(page, base_profile_url, limit_count=limit_count)

                        browser.close()

                        result_data = {
                            "url": activity_url,
                            "platform": "linkedin",
                            "type": tipe,
                            "subpath": canonical_subpath,
                            "limit_requested": limit_count,
                            "total_scraped": len(items),
                            "items": items,
                            "posts": items
                        }
                        return result_data, None

                except Exception as e:
                    browser.close()
                    err_msg = str(e)
                    if "net::ERR_TOO_MANY_REDIRECTS" in err_msg:
                        return None, "authwall"
                    return None, f"Extraction exception: {err_msg}"

        except Exception as crash_err:
            import traceback
            print("\n" + "="*60)
            print("PLAYWRIGHT CRASH (LinkedIn)")
            traceback.print_exc()
            print("="*60 + "\n")
            return None, f"Playwright Crash: {str(crash_err)}"

    # =========================================================================
    # EXECUTION STRATEGY
    # 1. If valid li_at cookie is present, try logged-in session first.
    # 2. If no li_at or logged-in gets authwall, fall back to stealth guest mode.
    # 3. If guest mode hits authwall and proxies exist, retry guest mode with proxy.
    # =========================================================================

    logged_in_err = None
    # Attempt 1: Logged-in mode (only if li_at is present)
    if has_li_at and essential_cookies:
        use_prx = bool(proxies)
        print(f"[LinkedIn Scraper] Attempting with authenticated session (li_at present, proxy={use_prx})...")
        data, err = run_browser_session(mode="logged_in", use_proxy=use_prx)
        if data:
            return data, None
        if err == "not_found":
            return None, "Account / profile not found on LinkedIn"
        logged_in_err = err
        print(f"[LinkedIn Scraper] Logged-in attempt resulted in '{err}'. Falling back to stealth guest mode...")

    # Attempt 2: Stealth Guest mode (direct connection)
    print("[LinkedIn Scraper] Attempting stealth guest mode (Google referer)...")
    data, err = run_browser_session(mode="guest", use_proxy=False)
    if data:
        return data, None
    if err == "not_found":
        return None, "Account / profile not found on LinkedIn"

    # Attempt 3: Stealth Guest mode with Proxy (if proxies are configured)
    if proxies and (err == "authwall" or err == "no_data_parsed" or (err and ("net::" in err or "timeout" in err.lower()))):
        print("[LinkedIn Scraper] Retrying stealth guest mode with proxy...")
        data, err = run_browser_session(mode="guest", use_proxy=True)
        if data:
            return data, None
        if err == "not_found":
            return None, "Account / profile not found on LinkedIn"

    if err == "authwall" or logged_in_err == "authwall":
        return None, (
            "Akses ke profil ini memerlukan autentikasi login (authwall) atau cookies LinkedIn Anda terkena checkpoint/challenge. "
            "Pastikan akun LinkedIn tidak terkunci/minta verifikasi dan unggah cookie 'li_at' yang aktif (sangat disarankan gunakan Residential Proxy)."
        )

    if err == "no_data_parsed":
        return None, "Could not parse LinkedIn profile details (DOM changed or page not fully loaded)"

    return None, err or logged_in_err or "Failed to extract LinkedIn profile."
