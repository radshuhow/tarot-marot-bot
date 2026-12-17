"""Generate original geometric emblems for the deck."""

from pathlib import Path
from seed import deck

out = Path("web/public/cards")
out.mkdir(exist_ok=True, parents=True)
symbols = "✧⚝☽♕♔☥♡☸∞⚿☯⚖♆✣☷♄ϟ☆☾☀♃◎"
for i, name in enumerate(deck):
    family = 0 if i < 22 else 1 + (i - 22) // 14
    symbol = symbols[i] if not family else " ⚚♧⚔⛤"[family]
    color = ["6438a5", "a64939", "27618c", "435098", "34675b"][family]
    rays = "".join(
        f'<path transform="rotate({360 * k / (i % 14 + 6):.3f})" d="M0 -61L6 -75L0 -94L-6 -75Z"/>'
        for k in range(i % 14 + 6)
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 320">
<title>{name}</title>
<defs><radialGradient id="g"><stop stop-color="#{color}"/><stop offset="1" stop-color="#130e2a"/></radialGradient></defs>
<rect width="220" height="320" rx="14" fill="url(#g)"/>
<g fill="none" stroke="#d4af37"><rect x="7" y="7" width="206" height="306" rx="10"/>
<path d="M15 72Q110 -38 205 72M15 248Q110 358 205 248"/>
<g transform="translate(110 160)">{rays}<circle r="56"/><circle r="49"/><circle r="98"/></g></g>
<g fill="#f5e6be" text-anchor="middle" font-family="serif"><text x="110" y="47" font-size="20">{i:02}</text>
<text x="110" y="182" font-size="66">{symbol}</text><text x="110" y="292" font-size="15">{name}</text></g></svg>"""
    (out / f"{i}.svg").write_text(svg)
