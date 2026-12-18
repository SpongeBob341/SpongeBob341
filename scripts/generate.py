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
        "moon_counts": dict(collections.Counter(r["language"] for r in source_repos if r["language"])),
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


def orbit_languages(data):
    """Keep the three major languages individually visible and group the tail."""
    ranked = data["languages"]
    counts = data["moon_counts"] if "moon_counts" in data else collections.Counter(
        repo.get("language") for repo in data["repos"].values() if repo.get("language")
    )
    groups = [(name, amount, counts.get(name, 0)) for name, amount in ranked[:3]]
    if len(ranked) > 3:
        visible = {name for name, _, _ in groups}
        count = sum(value for name, value in counts.items() if name not in visible)
        groups.append(("Other languages", sum(amount for _, amount in ranked[3:]), count))
    return groups


def orbital_positions(cx, cy, rx, ry, phase):
    """Sample a closed ellipse for a smooth, upright moving SVG group."""
    return [
        (
            round(cx + rx * math.cos(math.radians(phase) - 2 * math.pi * step / 72), 2),
            round(cy + ry * math.sin(math.radians(phase) - 2 * math.pi * step / 72), 2),
        )
        for step in range(73)
    ]


def planet_symbol(name, radius):
    scale = radius / 24
    if name == "Jupyter Notebook":
        return (f'<g transform="scale({scale:.3f})" fill="none" stroke="#fff7e8" stroke-width="2.1" stroke-linecap="round">'
                '<path d="M-12 -5 Q0 -16 12 -5 M-12 5 Q0 16 12 5"/>'
                '<circle cx="10" cy="-12" r="2" fill="#fff7e8" stroke="none"/>'
                '<circle cx="-11" cy="12" r="2.4" fill="#fff7e8" stroke="none"/></g>')
    if name == "Python":
        return (f'<g transform="scale({scale:.3f})" fill="#f5fbff">'
                '<path d="M-4-12h8q6 0 6 6v4q0 5-5 5h-9q-4 0-4 4v2h-3q-5 0-5-5v-5q0-5 5-5h7z"/>'
                '<path d="M-4-12h8q6 0 6 6v4q0 5-5 5h-9q-4 0-4 4v2h-3q-5 0-5-5v-5q0-5 5-5h7z" transform="rotate(180)" opacity=".88"/>'
                '<circle cx="3" cy="-8" r="1.6" fill="#32617e"/>'
                '<circle cx="-3" cy="8" r="1.6" fill="#32617e"/></g>')
    glyphs = {"ASP.NET": ".NET", "C++": "C++", "C#": "C#", "JavaScript": "JS", "TypeScript": "TS",
              "Other": "•••", "Other languages": "•••"}
    return label(0, radius * .22, glyphs.get(name, name[:3].upper()), max(7, radius * .64), WHITE, 750, "middle", True)


def moving_planet(index, name, amount, moons, positions, duration):
    radius = min(29, 12 + 20 * math.sqrt(amount / 100))
    color = color_for("Other" if name == "Other languages" else name)
    gradient = f"planet-{index}-surface"
    initial_x, initial_y = positions[0]
    content = (f'<defs><radialGradient id="{gradient}" cx=".32" cy=".25" r=".9">'
               '<stop stop-color="#ffffff" stop-opacity=".44"/>'
               f'<stop offset=".35" stop-color="{color}"/>'
               '<stop offset="1" stop-color="#080d1a"/></radialGradient></defs>'
               f'<g transform="translate({initial_x} {initial_y})">'
               f'<title>{escape(name)} · {amount:.1f}% · {moons} public source {"repository" if moons == 1 else "repositories"}</title>')
    if moons:
        distance = radius + 10
        content += f'<circle r="{distance}" fill="none" stroke="{color}" stroke-opacity=".30" stroke-width=".9"/>'
        moon_positions = []
        for moon in range(moons):
            angle = 2 * math.pi * moon / moons
            x, y = distance * math.cos(angle), distance * math.sin(angle)
            moon_positions.append(circle(round(x, 2), round(y, 2), 2.5, "#dbe8ff", .93))
        # Rotate within the planet's moving coordinate system.
        content += '<g>' + "".join(moon_positions)
        content += (f'<animateTransform attributeName="transform" type="rotate" from="0" to="360" '
                    f'dur="{9 + index * 3}s" repeatCount="indefinite"/></g>')
    content += circle(0, 0, radius + 4, color, .11)
    content += circle(0, 0, radius, f"url(#{gradient})")
    content += f'<circle r="{radius}" fill="none" stroke="{color}" stroke-width="1" stroke-opacity=".85"/>'
    if index == 1:
        content += f'<ellipse rx="{radius * 1.48:.2f}" ry="{radius * .32:.2f}" transform="rotate(-19)" fill="none" stroke="#d4e7ff" stroke-opacity=".68" stroke-width="1.2"/>'
    content += planet_symbol(name, radius)
    translations = ";".join(f"{x} {y}" for x, y in positions)
    content += (f'<animateTransform attributeName="transform" type="translate" values="{translations}" '
                f'dur="{duration}s" calcMode="linear" repeatCount="indefinite"/></g>')
    return content


def moving_comet(push, index):
    nicknames = {
        "Advanced-ResNet-Image-Classification": "ResNet image classification",
        "Llama-3.2-3B-SFT-Experiment": "Llama 3.2 fine-tuning",
        "HackerRank-Orchestrate": "HackerRank Orchestrate",
        "Formula-1-Podium-Prediction": "F1 podium prediction",
    }
    name = push["name"]
    caption = nicknames.get(name, name.replace("_", " "))
    if len(caption) > 30:
        caption = caption[:29] + "…"
    lane = (108, 466, 108)[index]
    delay = (-6, -10, -19)[index]
    # Leave the animation a sensible resting location for static SVG renderers.
    x = (220, 610, 920)[index]
    return (f'<g transform="translate({x} {lane})" opacity=".86">'
            f'<title>{escape(name)} · pushed {escape(push["date"])}</title>'
            '<path d="M-94 -15 L-2 0" stroke="url(#comet-tail)" stroke-width="2" stroke-linecap="round"/>'
            '<circle r="9" fill="url(#comet-glow)"/>'
            + circle(0, 0, 2.8, "#f3f8ff")
            + label(11, -7, caption, 11, "#c1d1e9", 550, mono=True)
            + f'<animateTransform attributeName="transform" type="translate" from="-275 {lane}" '
              f'to="1130 {lane + 23}" dur="26s" begin="{delay}s" repeatCount="indefinite"/></g>')


def render_solar(data):
    groups = orbit_languages(data)
    cx, cy = 450, 304
    # Wider and slower outer trajectories leave room for the moving planets.
    tracks = [(126, 93, 30, 23), (216, 143, 207, 32),
              (301, 182, 312, 43), (374, 209, 146, 57)]
    contents = (
        '<defs><radialGradient id="nebula" cx=".5" cy=".5" r=".5">'
        '<stop stop-color="#23517c" stop-opacity=".20"/><stop offset="1" stop-color="#142740" stop-opacity="0"/>'
        '</radialGradient><linearGradient id="comet-tail"><stop stop-color="#7aa6dc" stop-opacity="0"/>'
        '<stop offset="1" stop-color="#c8e2ff" stop-opacity=".86"/></linearGradient>'
        '<radialGradient id="comet-glow"><stop stop-color="#b9dcff" stop-opacity=".58"/>'
        '<stop offset="1" stop-color="#a8caff" stop-opacity="0"/></radialGradient></defs>'
        f'<ellipse cx="{cx}" cy="{cy}" rx="410" ry="232" fill="url(#nebula)"/>'
    )
    for rx, ry, _, _ in tracks[:len(groups)]:
        contents += (f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" '
                     'stroke="#728fbd" stroke-opacity=".25" stroke-width=".9" stroke-dasharray="2 6"/>')
    for index, push in enumerate(data["pushes"][:3]):
        contents += moving_comet(push, index)
    contents += '<g opacity=".45">'
    contents += f'<circle cx="{cx}" cy="{cy}" r="58" stroke="{GOLD}" stroke-width=".7" fill="none"/>'
    contents += '<animate attributeName="opacity" values=".25;.65;.25" dur="5s" repeatCount="indefinite"/></g>'
    contents += avatar(cx, cy, 44, data["avatar"])
    for index, ((name, amount, moons), (rx, ry, phase, duration)) in enumerate(zip(groups, tracks)):
        positions = orbital_positions(cx, cy, rx, ry, phase)
        contents += moving_planet(index, name, amount, moons, positions, duration)
    contents += section(32, 35, "SOLAR SYSTEM  /  @" + USER.lower())
    contents += label(32, 76, "My coding universe.", 34, WHITE, 750)
    contents += label(868, 34, "PUBLIC GITHUB DATA", 11, MUTED, 600, "end", True, .8)
    contents += label(868, 54, "Updated " + data["date"] + " UTC", 11, MUTED, 500, "end", True)
    contents += f'<path d="M32 540H868" stroke="#334663" stroke-opacity=".65"/>'
    for index, (name, amount, moons) in enumerate(groups):
        left = 32 + index * 211
        color = color_for("Other" if name == "Other languages" else name)
        contents += circle(left + 8, 563, 6.5, color)
        contents += label(left + 21, 567, name, 13, WHITE, 650)
        contents += label(left + 21, 590, f"{amount:.1f}%", 19, color, 700, mono=True)
        contents += label(left + 105, 588, f"{moons} {'repo' if moons == 1 else 'repos'}", 11, MUTED, 500, mono=True)
    contents += label(32, 614, "PLANETS · language share    MOONS · public source repos    COMETS · latest repository pushes", 11, MUTED, 500, mono=True)
    svg("solar-system.svg", 900, 632, "Animated solar system showing code languages, repositories and latest pushes", contents, 19)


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
