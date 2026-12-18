"""Build the profile's self-contained SVG cards from public GitHub data."""

import argparse
import base64
import collections
import datetime as dt
import html
import json
import math
import os
import random
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
USER = "SpongeBob341"
API = "https://api.github.com"
TOKEN = os.environ.get("GH_TOKEN", "")
GOLD = "#ffd378"
WHITE = "#f1f5ff"
MUTED = "#a9b7d1"
COLORS = {
    "Jupyter Notebook": "#f37726", "Python": "#478ebd", "ASP.NET": "#bc76fa",
    "JavaScript": "#f1d05f", "TypeScript": "#578ee9", "C#": "#82c86a",
    "C++": "#f074a8", "HTML": "#ee6950", "CSS": "#b292f5", "Other": "#8694ac",
}
FEATURED = [
    ("Agent_Project", "Inference-time reasoning agent", "Planning, PAL, CoT, ReAct and self-consistency.", "Python"),
    ("Formula-1-Podium-Prediction", "F1 podium prediction", "Pre-race machine learning · 93.4% test ROC-AUC.", "Jupyter Notebook"),
    ("Llama-3.2-3B-SFT-Experiment", "Llama 3.2 fine-tuning", "QLoRA, SFT, ORPO alignment and model evaluation.", "Jupyter Notebook"),
    ("HackerRank-Orchestrate", "AI privacy auditor", "Evidence-driven deletion audits and verification.", "Python"),
]


def request(url, payload=None, authenticated=True):
    headers = {"User-Agent": "SpongeBob341-profile-readme", "Accept": "application/vnd.github+json"}
    if TOKEN and authenticated:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps(payload).encode() if payload else None
    if data:
        headers["Content-Type"] = "application/json"
    with urlopen(Request(url, data=data, headers=headers), timeout=25) as response:
        return response.read(), response.headers.get_content_type()


def api(path, payload=None):
    return json.loads(request(API + path, payload)[0])


def contributions(today):
    start = dt.date(today.year, 1, 1)
    calendar_start = min(start, today - dt.timedelta(weeks=27))
    result = api("/graphql", {
        "query": """query($login:String!, $from:DateTime!, $to:DateTime!) {
          user(login:$login) {
            contributionsCollection(from:$from,to:$to) {
              contributionCalendar { weeks { contributionDays { date contributionCount } } }
            }
          }
        }""",
        "variables": {
            "login": USER,
            "from": calendar_start.isoformat() + "T00:00:00Z",
            "to": today.isoformat() + "T23:59:59Z",
        },
    })
    if result.get("errors"):
        raise RuntimeError("GitHub contribution calendar unavailable")
    weeks = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {day["date"]: day["contributionCount"] for week in weeks for day in week["contributionDays"]}


def collect():
    today = dt.datetime.now(dt.timezone.utc).date()
    profile = api(f"/users/{USER}")
    repositories = []
    for page in range(1, 101):
        batch = api(f"/users/{USER}/repos?type=owner&per_page=100&page={page}")
        repositories.extend(repo for repo in batch if not repo["private"])
        if len(batch) < 100:
            break
    source_repos = [r for r in repositories if not r["fork"] and r["name"].lower() != USER.lower()]
    totals = collections.Counter()
    for repo in source_repos:
        totals.update(api(f"/repos/{USER}/{repo['name']}/languages"))
    total = sum(totals.values())
    languages = [[name, amount * 100 / total] for name, amount in totals.most_common(5)] if total else []
    remainder = total - sum(amount for _, amount in totals.most_common(5))
    if remainder:
        languages.append(["Other", remainder * 100 / total])
    avatar_url = profile["avatar_url"]
    separator = "&" if "?" in avatar_url else "?"
    avatar, content_type = request(avatar_url + separator + "s=200", authenticated=False)
    if content_type not in ("image/png", "image/jpeg", "image/webp", "image/gif"):
        raise RuntimeError("Unexpected GitHub avatar format")
    try:
        activity = contributions(today)
    except (OSError, RuntimeError, KeyError, TypeError) as exc:
        print(f"Contribution calendar unavailable: {type(exc).__name__}")
        activity = None
    return {
        "date": today.isoformat(), "name": profile["name"] or USER,
        "location": profile.get("location") or "",
        "followers": profile["followers"], "public_repos": profile["public_repos"],
        "stars": sum(r["stargazers_count"] for r in repositories),
        "languages": languages, "activity": activity,
        "avatar": f"data:{content_type};base64," + base64.b64encode(avatar).decode(),
        "repos": {r["name"]: {"language": r["language"], "stars": r["stargazers_count"], "forks": r["forks_count"]}
                  for r in repositories},
        "pushes": [{"name": r["name"], "date": r["pushed_at"][:10]}
                   for r in sorted(source_repos, key=lambda r: r["pushed_at"] or "", reverse=True)
                   if r["pushed_at"]][:3],
    }


def escape(value):
    return html.escape(str(value), quote=True)


def label(x, y, value, size=15, color=WHITE, weight=400, align="start", mono=False, spacing=0):
    family = "Consolas, Menlo, monospace" if mono else "Segoe UI, Helvetica, Arial, sans-serif"
    return (f'<text x="{x}" y="{y}" fill="{color}" font-family="{family}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{align}" letter-spacing="{spacing}">{escape(value)}</text>')


def circle(x, y, radius, color, opacity=1):
    return f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}" opacity="{opacity}"/>'


def rect(x, y, width, height, color, radius=0):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{color}"/>'


def section(x, y, value):
    return label(x, y, value, 13, GOLD, 700, mono=True, spacing=2)


def background(width, height, seed=41):
    rng = random.Random(seed)
    stars = []
    for _ in range(max(20, width * height // 5500)):
        x = round(rng.uniform(12, width - 12), 1)
        y = round(rng.uniform(12, height - 12), 1)
        stars.append(circle(x, y, rng.choice([0.55, 0.7, 1, 1.35]), "#d9ebff", rng.choice([.15, .25, .42, .62])))
    return (f'<defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#101930"/>'
            '<stop offset=".52" stop-color="#0b1121"/><stop offset="1" stop-color="#070b16"/>'
            '</linearGradient><radialGradient id="sun-glow"><stop stop-color="#ffd378" stop-opacity=".45"/>'
            '<stop offset="1" stop-color="#ffd378" stop-opacity="0"/></radialGradient></defs>'
            + rect(0.5, .5, width - 1, height - 1, "url(#bg)", 18)
            + f'<rect x=".5" y=".5" width="{width-1}" height="{height-1}" rx="18" stroke="#25334f" fill="none"/>'
            + "".join(stars))


def svg(name, width, height, title, contents, seed=41):
    markup = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
              f'width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">'
              f'<title>{escape(title)}</title>{background(width, height, seed)}'
              f'<clipPath id="card-bound"><rect x="0" y="0" width="{width}" height="{height}" rx="18"/></clipPath>'
              f'<g clip-path="url(#card-bound)">{contents}</g></svg>\n')
    (ROOT / "assets" / name).write_text(markup, encoding="utf-8")


def avatar(x, y, radius, photo):
    return (circle(x, y, radius * 2.65, "url(#sun-glow)")
            + f'<clipPath id="avatar-clip"><circle cx="{x}" cy="{y}" r="{radius - 3}"/></clipPath>'
            + f'<image x="{x - radius}" y="{y - radius}" width="{radius * 2}" height="{radius * 2}" '
            f'xlink:href="{escape(photo)}" preserveAspectRatio="xMidYMid slice" clip-path="url(#avatar-clip)"/>'
            + f'<circle cx="{x}" cy="{y}" r="{radius}" fill="none" stroke="{GOLD}" stroke-width="3.5"/>')


def planet(x, y, r, color, rings=False):
    body = circle(x, y, r, color)
    body += f'<ellipse cx="{x - r * .23}" cy="{y - r * .32}" rx="{r * .48}" ry="{r * .25}" fill="#ffffff" opacity=".15" transform="rotate(-28 {x} {y})"/>'
    body += f'<path d="M {x-r*.73} {y+r*.58} Q {x} {y+r*.98} {x+r*.83} {y+r*.43}" stroke="#08101e" stroke-width="2" opacity=".24" fill="none"/>'
    if rings:
        body += f'<ellipse cx="{x}" cy="{y}" rx="{r * 1.75}" ry="{r * .34}" fill="none" stroke="#d1d9f0" stroke-width="1.2" opacity=".75" transform="rotate(-12 {x} {y})"/>'
    return body


def color_for(name):
    return COLORS.get(name, "#7fa5e9")


def percentage(value):
    return f"{value:.0f}%" if value >= 1 else f"{value:.1f}%"


def render_solar(data):
    contents = section(32, 37, "SOLAR SYSTEM  /  @" + USER.lower())
    contents += label(32, 80, "My coding universe.", 34, WHITE, 750)
    contents += label(32, 105, "Languages in orbit. Projects as moons.", 15, MUTED)
    if data.get("reference"):
        contents += label(868, 37, "REFERENCE SNAPSHOT", 10, MUTED, 500, "end", True)
    cx, cy = 450, 264
    positions = [(20, 112, 66), (204, 155, 88), (-34, 205, 112), (153, 255, 139), (39, 300, 155), (188, 345, 168)]
    for _, rx, ry in positions[:len(data["languages"])]:
        contents += (f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" '
                     'stroke="#6e8ab9" stroke-opacity=".28" stroke-dasharray="3 7"/>')
    contents += avatar(cx, cy, 41, data["avatar"])
    for index, ((name, amount), (angle, rx, ry)) in enumerate(zip(data["languages"], positions)):
        radians = math.radians(angle)
        x = round(cx + rx * math.cos(radians), 2)
        y = round(cy + ry * math.sin(radians), 2)
        radius = round(10 + 18 * math.sqrt(amount / 100), 1)
        color = color_for(name)
        contents += planet(x, y, radius, color, rings=index == 1)
        moon_count = sum(1 for item in data["repos"].values() if item.get("language") == name)
        moon_group = ""
        for moon in range(min(4, moon_count)):
            a = math.radians(-70 + moon * 82)
            mx, my = x + (radius + 9) * math.cos(a), y + (radius + 9) * math.sin(a)
            moon_group += circle(round(mx, 1), round(my, 1), 2.8, "#e3ecff", .85)
        if moon_group:
            contents += (f'<g>{moon_group}<animateTransform attributeName="transform" type="rotate" '
                         f'from="0 {x} {y}" to="360 {x} {y}" dur="{32 + index * 9}s" '
                         'repeatCount="indefinite"/></g>')
        contents += label(x, y + radius + 20, name, 12, WHITE, 650, "middle")
        contents += label(x, y + radius + 35, percentage(amount), 11, color, 600, "middle", True)
    contents += label(cx, cy + 62, "DIVYANSH", 11, GOLD, 650, "middle", True, 1.7)
    if data["pushes"]:
        contents += '<defs><linearGradient id="tail"><stop stop-color="#a4c6ff" stop-opacity="0"/><stop offset="1" stop-color="#e4edff"/></linearGradient></defs>'
        contents += '<g transform="rotate(-22 755 124)"><path d="M715 124H803" stroke="url(#tail)" stroke-width="2" stroke-linecap="round"/><circle cx="803" cy="124" r="3.4" fill="#f4f7ff"/></g>'
        contents += section(32, 435, "RECENT COMET")
        contents += label(32, 457, data["pushes"][0]["name"], 13, WHITE, 650)
        contents += label(32, 475, data["pushes"][0]["date"] + " · latest repository push", 11, MUTED, mono=True)
    else:
        contents += label(32, 465, "Recent pushes appear after the first refresh.", 12, MUTED)
    contents += label(868, 448, "PLANETS = LANGUAGES", 11, MUTED, 600, "end", True)
    contents += label(868, 466, "MOONS = REPOSITORIES", 11, MUTED, 600, "end", True)
    contents += label(868, 484, "COMETS = RECENT PUSHES", 11, MUTED, 600, "end", True)
    svg("solar-system.svg", 900, 506, "Solar system of GitHub languages and projects", contents, 19)


def render_profile(data):
    content = section(32, 36, "THE SUN")
    content += label(32, 79, data["name"].strip(), 36, WHITE, 750)
    content += label(32, 110, "Building AI agents, training models and exploring machine learning.", 17, MUTED)
    stats = [f"{data['public_repos']} public repositories"]
    if data.get("followers") is not None:
        stats.append(f"{data['followers']} followers")
    if data.get("stars") is not None:
        stats.append(f"{data['stars']} stars")
    if data["location"]:
        stats.insert(0, data["location"])
    content += label(32, 151, "  ·  ".join(stats), 14, "#c2cde1", 500, mono=True)
    content += avatar(795, 96, 63, data["avatar"])
    svg("sun.svg", 900, 186, "Divyansh Singh profile", content, 62)


def render_projects(data):
    for index, (name, title, description, fallback_language) in enumerate(FEATURED, 1):
        repo = data["repos"].get(name, {})
        language = repo.get("language") or fallback_language
        color = color_for(language)
        content = section(23, 32, f"MOON {index:02d}")
        content += planet(397, 31, 12, color, rings=True)
        content += label(23, 68, title, 23, WHITE, 750)
        content += label(23, 93, name, 12, "#b7c4de", mono=True)
        content += label(23, 123, description, 13, MUTED)
        content += circle(29, 164, 5, color)
        content += label(42, 168, language, 12, WHITE, 600, mono=True)
        if repo.get("stars") is not None:
            content += label(397, 168, f"★ {repo['stars']}   ·   forks {repo['forks']}", 12, MUTED, 500, "end", True)
        else:
            content += label(397, 168, "↗  EXPLORE", 12, GOLD, 600, "end", True)
        svg(f"moon-{index:02d}.svg", 440, 190, f"{title}: {description}", content, 90 + index)


def render_languages(data):
    height = 100 + max(1, len(data["languages"])) * 44
    content = section(32, 35, "PLANETS  /  LANGUAGE MIX")
    subtitle = "Reference screenshot · updates from GitHub after the first refresh" if data.get("reference") else "Share of code bytes in public, non-fork repositories"
    content += label(32, 58, subtitle, 13, MUTED)
    for i, (name, amount) in enumerate(data["languages"]):
        y = 80 + i * 44
        color = color_for(name)
        content += planet(43, y + 9, 9, color)
        content += label(64, y + 14, name, 15, WHITE, 600)
        content += rect(270, y, 505, 17, "#263047", 8.5)
        content += rect(270, y, max(3, 505 * amount / 100), 17, color, 8.5)
        content += label(865, y + 14, percentage(amount), 15, WHITE, 600, "end", True)
    if not data["languages"]:
        content += label(32, 99, "Language statistics are unavailable.", 15, MUTED)
    svg("planets.svg", 900, height, "Language distribution", content, 123)


def streaks(activity, today):
    dates = sorted(dt.date.fromisoformat(day) for day, count in activity.items() if count)
    longest = running = 0
    previous = None
    for day in dates:
        running = running + 1 if previous and (day - previous).days == 1 else 1
        longest = max(longest, running)
        previous = day
    end = today if activity.get(today.isoformat()) else today - dt.timedelta(days=1)
    current = 0
    while activity.get(end.isoformat(), 0):
        current += 1
        end -= dt.timedelta(days=1)
    total = sum(count for date, count in activity.items() if date.startswith(str(today.year)))
    return current, longest, total


def render_activity(data):
    today = dt.date.fromisoformat(data["date"])
    activity = data["activity"]
    content = section(32, 35, "ORBIT LOG  /  26 WEEKS")
    content += label(32, 58, "GitHub contribution calendar", 13, MUTED)
    palette = ["#202b42", "#304b88", "#465fc1", "#8f9fff", GOLD]
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 25 * 7)
    visible_counts = [
        count for date, count in (activity or {}).items()
        if start.isoformat() <= date <= today.isoformat()
    ]
    biggest = max(visible_counts, default=1) or 1
    for week in range(26):
        for weekday in range(7):
            day = start + dt.timedelta(weeks=week, days=weekday)
            count = (activity or {}).get(day.isoformat(), 0)
            level = min(4, math.ceil(count * 4 / biggest)) if count else 0
            if day > today:
                continue
            content += f'<g><title>{day.isoformat()}: {count if activity is not None else "unavailable"}</title>'
            content += rect(32 + week * 19, 85 + weekday * 19, 15, 15, palette[level], 3) + "</g>"
    content += label(32, 238, "LESS", 10, MUTED, 500, mono=True)
    for i, shade in enumerate(palette):
        content += rect(76 + i * 16, 227, 12, 12, shade, 2)
    content += label(166, 238, "MORE", 10, MUTED, 500, mono=True)
    values = streaks(activity, today) if activity is not None else ("—", "—", "—")
    for i, (caption, value) in enumerate(zip(["CURRENT STREAK · DAYS", "LONGEST STREAK · DAYS", f"{today.year} CONTRIBUTIONS"], values)):
        y = 91 + i * 57
        content += label(560, y, caption, 11, MUTED, 500, mono=True, spacing=.7)
        content += label(560, y + 30, value, 25, WHITE, 750)
    footer = "Calendar refresh pending · open the profile for current contributions" if activity is None else "Last refreshed " + data["date"] + " UTC"
    content += label(32, 268, footer, 11, MUTED)
    svg("orbit-log.svg", 900, 285, "26-week contribution heatmap and contribution statistics", content, 225)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, help="Render using a local data snapshot instead of the API")
    args = parser.parse_args()
    data = json.loads(args.snapshot.read_text(encoding="utf-8")) if args.snapshot else collect()
    (ROOT / "assets").mkdir(exist_ok=True)
    render_solar(data)
    render_profile(data)
    render_projects(data)
    render_languages(data)
    render_activity(data)


if __name__ == "__main__":
    main()
