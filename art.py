"""Build a self-contained, deterministic SVG deck and night landscape."""

import math
import random

from catalog import ROOT, deck

OUT = ROOT / "web/public"
STAR = "M0 -10 Q1 -1 7 0 Q1 1 0 10 Q-1 1 -7 0 Q-1 -1 0 -10Z"
MOON = "M17 -51 A54 54 0 1 0 47 34 A48 48 0 0 1 17 -51Z"
MAJOR = [
    "M-54 40L-14 -29L4 4L20 -20L54 40ZM-33 4L-14 -2L-8 7L2 1M25 -42a10 10 0 1 1 -20 0a10 10 0 1 1 20 0",
    "M-36 46L30 -33M-44 39L22 -40L30 -33M25 -58V-44M43 -38H54M45 -55L36 -46",
    MOON,
    "M-47 -28L-34 21Q0 36 34 21L47 -28L21 0L0 -45L-21 0ZM-33 32Q0 46 33 32",
    "M-38 33H38L42 -38L24 -20L0 -45L-24 -20L-42 -38ZM0 -28V23M-20 -4H20",
    "M0 52V-52M-32 0H32M-25 -17H25M-16 -34H16M-18 45H18",
    "M0 47C-114 -34 -12 -63 0 -19C12 -63 114 -34 0 47ZM0 -16V34",
    "M-50 7L0 -45L50 7L0 -16ZM-50 36L0 -16L50 36L0 9Z",
    "M0 0C-73 -90 -73 90 0 0C73 -90 73 90 0 0Z",
    "M-24 39L-32 -21L0 -40L32 -21L24 39ZM0 -39V-57M-31 -21H31M-25 25H25M0 -14L9 3L0 19L-9 3Z",
    "M0 -45A45 45 0 1 0 .1 -45M0 -45V45M-45 0H45M-32 -32L32 32M32 -32L-32 32",
    "M0 -45V43M-24 43H24M-41 -22H41M-34 -22L-54 17H-14ZM34 -22L14 17H54ZM-54 17Q-34 40 -14 17M14 17Q34 40 54 17",
    "M-41 -38H41M0 -38V26M-21 -26L21 6M-28 6L0 19L28 6M0 26a13 13 0 1 0 .1 0",
    "M-46 45Q-46 -33 19 -41Q30 22 -46 45ZM-46 45L10 -30M-29 25L-27 -8M-12 6L6 4",
    "M-38 -44H38Q33 -7 0 0Q-33 -7 -38 -44ZM-38 44H38Q33 7 0 0Q-33 7 -38 44ZM-22 -27H22M-23 36L0 18L23 36Z",
    "M0 45L-31 -10L-42 -41L-10 -19H10L42 -41L31 -10ZM-22 -3L-6 3M22 -3L6 3",
    "M-31 43L-23 -20H23L31 43ZM-4 -51L-17 -19L2 -23L-12 10L23 -32L6 -29L19 -51Z",
    "M0 -55L8 -9L44 -35L14 0L53 14L9 9L0 55L-9 9L-53 14L-14 0L-44 -35L-8 -9Z",
    MOON,
    "M0 -31A31 31 0 1 0 .1 -31M0 -50V-37M0 50V37M-50 0H-37M50 0H37M-36 -36L-26 -26M36 -36L26 -26M-36 36L-26 26M36 36L26 26",
    "M-34 22L-45 0L-24 1Q7 -11 27 -45L49 1Q14 -4 -19 13ZM-18 13L-6 39L10 30L-2 6",
    "M0 -48A48 48 0 1 0 .1 -48M0 -48C-36 -41 -36 41 0 48C36 41 36 -41 0 -48M-48 0H48M-40 -24Q0 -8 40 -24M-40 24Q0 8 40 24",
]
SUITS = [
    "M-5 51L-6 -32L0 -53L6 -32L5 51ZM-6 8Q-37 4 -33 -22Q-12 -16 -6 8M6 -9Q37 -13 33 -39Q12 -33 6 -9",
    "M-35 -35H35Q31 5 0 12Q-31 5 -35 -35ZM0 12V34L24 44H-24L0 34M-32 -20Q0 -9 32 -20",
    "M0 -58L11 -32L7 21H-7L-11 -32ZM0 -40V46M-31 27Q0 16 31 27M0 42L7 49L0 56L-7 49Z",
    "M0 -48A48 48 0 1 0 .1 -48M0 -41L24 33L-39 -12H39L-24 33Z",
]


def star(x, y, scale=1):
    return f'<path transform="translate({x} {y}) scale({scale})" fill="#ffe5a6" stroke="none" d="{STAR}"/>'


def card(index, name):
    back = index < 0
    suit = 0 if index < 22 else 1 + (index - 22) // 14
    color = ["593b92", "914457", "245988", "444fa0", "286559"][suit]
    icon = MOON if back else MAJOR[index] if not suit else SUITS[suit - 1]
    fill = "url(#foil)" if back or index in (2, 18) else "none"
    rays = "".join(
        f'<path transform="rotate({i * 5})" d="M0 -61V-{[91, 73, 82, 73][i % 4]}"/>'
        for i in range(72)
    )
    corners = "".join(
        f'<g transform="translate({x} {y}) scale({sx} {sy})"><path d="M0 42Q5 4 42 0M0 14L14 0M6 22L13 13L22 6"/>{star(20, 20, 0.6)}</g>'
        for x, sx in [(14, 1), (206, -1)]
        for y, sy in [(14, 1), (346, -1)]
    )
    number = index if not suit else (index - 22) % 14 + 1
    labels = (
        (
            star(110, 52, 2)
            + star(110, 308, 2)
            + star(129, 170, 1.85)
            + star(153, 155, 0.68)
        )
        if back
        else (
            f'<text x="110" y="52" font-size="22">{number:02}</text><text x="110" y="319" font-size="16">{name}</text>'
        )
    )
    dots = "".join(
        f'<circle cx="{x}" cy="{y}" r="1.2"/>'
        for x, y in [
            (72, 63),
            (148, 63),
            (72, 297),
            (148, 297),
            (42, 89),
            (178, 89),
            (42, 271),
            (178, 271),
        ]
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 360">
<title>{name}</title>
<defs>
<radialGradient id="ink" r="68%"><stop stop-color="#{color}"/><stop offset=".72" stop-color="#211743"/><stop offset="1" stop-color="#100e28"/></radialGradient>
<linearGradient id="foil" x2=".65" y2="1"><stop stop-color="#d99a4e"/><stop offset=".38" stop-color="#fff1be"/><stop offset=".74" stop-color="#efba73"/><stop offset="1" stop-color="#fff0bc"/></linearGradient>
</defs>
<rect x="1" y="1" width="218" height="358" rx="13" fill="url(#ink)" stroke="#eac486" stroke-width="2"/>
<g stroke="#edc384" stroke-linejoin="round" fill="none">
<rect x="8" y="8" width="204" height="344" rx="8"/><rect x="14" y="14" width="192" height="332" rx="3" opacity=".72"/>
{corners}<path d="M30 114Q110 0 190 114M30 246Q110 360 190 246M52 91Q110 34 168 91M52 269Q110 326 168 269" opacity=".85"/>
<g transform="translate(110 180)"><g stroke-width=".9">{rays}</g>
<circle r="60"/><circle r="70" stroke-dasharray="1 5"/><circle r="89" opacity=".45"/>
<path d="{icon}" fill="{fill}" stroke-width="2.2"/></g></g>
{star(110, 86)}{star(110, 274)}{star(22, 180, 0.8)}{star(198, 180, 0.8)}
<g fill="#ffe7b3" font-family="Georgia,serif" text-anchor="middle">{dots}{labels}</g></svg>"""


def night():
    rng = random.Random(437)
    parts = [
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 760" preserveAspectRatio="xMidYMid slice">
    <defs>
    <radialGradient id="sky" cx=".5" cy=".52" r=".66">
    <stop stop-color="#efae98"/><stop offset=".22" stop-color="#9266bd"/><stop offset=".5" stop-color="#46337e"/><stop offset="1" stop-color="#14102c"/>
    </radialGradient>
    <linearGradient id="haze" x2="0" y2="1"><stop stop-color="#151027" stop-opacity="0"/><stop offset="1" stop-color="#100d23"/></linearGradient>
    </defs><rect width="900" height="760" fill="url(#sky)"/>"""
    ]
    for _ in range(480):
        x, y = rng.randrange(900), rng.randrange(450)
        parts.append(
            f'<circle cx="{x}" cy="{y}" r="{rng.choice([0.6, 0.9, 1.4])}" fill="#fff4e1" opacity="{rng.randrange(2, 9) / 10}"/>'
        )
    for x, y in [
        (127, 159),
        (199, 88),
        (310, 61),
        (677, 139),
        (708, 250),
        (210, 294),
        (624, 54),
        (793, 84),
    ]:
        parts.append(star(x, y, 1.25))
    for radius in (249, 258, 340):
        parts.append(
            f'<circle cx="450" cy="299" r="{radius}" fill="none" stroke="#f4d998" opacity=".25"/>'
        )
    for i, color in enumerate(["#70558e", "#503c74", "#352858", "#211b41", "#15122d"]):
        y = 297 + i * 48
        ridge = []
        for x in range(0, 901, 4):
            offset = 1 - abs(x - 450) / 450
            height = (
                y
                + 142 * offset
                + math.sin(x / 41 + i * 8) * 26
                + math.sin(x / 11) * 6
                + rng.randint(-7, 7)
            )
            ridge.append(f"{x} {height:.0f}")
        parts.append(f'<path d="M0 760L{" ".join(ridge)}V760Z" fill="{color}"/>')
    return (
        "".join(parts)
        + '<rect y="320" width="900" height="440" fill="url(#haze)"/></svg>'
    )


if __name__ == "__main__":
    (OUT / "cards").mkdir(exist_ok=True, parents=True)
    for i, name in enumerate(deck):
        (OUT / f"cards/{i}.svg").write_text(
            card(i, name), encoding="utf-8", newline="\n"
        )
    (OUT / "back.svg").write_text(card(-1, "Луна"), encoding="utf-8", newline="\n")
    (OUT / "night.svg").write_text(night(), encoding="utf-8", newline="\n")
