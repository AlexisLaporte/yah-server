"""Le Markdown d'un texte écrit par une session ou une autre personne, dans les pages sans script. Le texte n'est pas sûr : tout y est échappé d'abord,
son HTML s'affiche tel quel, et aucun lien ni aucune image n'en sort : une adresse reste du texte."""
import re

from .ui import esc

HEAD = re.compile(r"#{1,6}\s+(\S.*)$")
ITEM = re.compile(r"(\s*)(?:([-*+])|(\d{1,9})[.)])\s+(.*)$")
# Les longueurs sont bornées : un texte plein de marques jamais fermées ne doit pas coûter plus cher à relire.
QUOTE = re.compile(r">\s?")
RULE = re.compile(r"\s*([-*_])(?:\s*\1){2,}\s*$")
FENCE = re.compile(r"\s*(```|~~~)")
CODE = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"!?\[([^\]\n]{0,300})\]\(([^)\s]{1,2000})\)")
BOLD = re.compile(r"\*\*(?=\S)([^\n]{1,600}?)(?<=\S)\*\*")
SLANTED = re.compile(r"(?<![\w*])\*(?=[^\s*])([^*\n]{1,600}?)(?<=\S)\*(?![\w*])")


def words(text: str) -> str:
    """Le gras, l'italique et le code d'un passage. Ce qui est en code n'est pas relu."""
    parts = CODE.split(text)
    return "".join(f"<code>{esc(part)}</code>" if at % 2 else SLANTED.sub(r"<em>\1</em>", BOLD.sub(r"<b>\1</b>", LINK.sub(r"\1 (\2)", esc(part))))
                   for at, part in enumerate(parts))


def prose(text: str) -> str:
    done, held, kind = [], [], ""

    def flush() -> None:
        nonlocal held, kind
        if held:
            done.append({"p": lambda: f"<p>{words(chr(10).join(held))}</p>", "pre": lambda: f"<pre>{esc(chr(10).join(held))}</pre>",
                         "quote": lambda: f"<blockquote>{words(chr(10).join(held))}</blockquote>",
                         "list": lambda: f'<ul>{"".join(item(*one) for one in held)}</ul>'}[kind]())
        held, kind = [], ""

    def hold(wanted: str, value) -> None:
        nonlocal kind
        if kind != wanted:
            flush()
            kind = wanted
        held.append(value)
    for line in text.replace("\r\n", "\n").split("\n"):
        if FENCE.match(line):
            was = kind
            flush()
            kind = "" if was == "pre" else "pre"
        elif kind == "pre":
            held.append(line)
        elif not line.strip() or RULE.match(line):
            flush()
        elif found := HEAD.match(line):
            flush()
            done.append(f"<h3>{words(found[1])}</h3>")
        elif found := ITEM.match(line):
            hold("list", (len(found[1].expandtabs(4)), found[3], found[4]))
        elif QUOTE.match(line):
            hold("quote", QUOTE.sub("", line, count=1))
        elif kind == "list" and line[0].isspace():
            depth, number, said = held[-1]
            held[-1] = (depth, number, f"{said}\n{line.strip()}")
        else:
            hold("p", line)
    flush()
    return f'<div class="prose">{"".join(done)}</div>'


def item(depth: int, number: str | None, said: str) -> str:
    kind = " ".join(filter(None, ("deep" if depth > 1 else "", "num" if number else "")))
    return f'<li{f" class=\"{kind}\"" if kind else ""}>{f"{number}. " if number else ""}{words(said)}</li>'


def untitled(text: str) -> str:
    """Sans son titre de tête, que la page dit déjà."""
    title, _, rest = text.strip().partition("\n")
    return rest.strip("\n") if title.startswith("# ") and rest.strip() else text


def plain(text: str) -> str:
    """Le même texte sans ses marques ni son titre de tête, pour un extrait. Pas échappé."""
    kept = []
    for line in untitled(text).strip().split("\n"):
        if FENCE.match(line) or RULE.match(line):
            continue
        found = HEAD.match(line) or ITEM.match(line)
        kept.append(QUOTE.sub("", found[found.lastindex] if found else line, count=1))
    said = "\n".join(kept).strip()
    for mark in (LINK, BOLD, SLANTED, CODE):
        said = mark.sub(r"\1", said)
    return said
