"""Le Markdown des textes dans les pages sans script : mis en forme, jamais interprété."""
import time

from yah.ui_prose import plain, prose

TEXT = """# En cours

- **Cap** : finir `la **page**`
  et la suite
  - avec *soin*
2. deuxième

## Règles
Une ligne
et la suivante

> dit ainsi

```
<b>x</b> **brut**
```"""


def test_the_marks_become_shapes():
    page = prose(TEXT)
    for wanted in ("<h3>En cours</h3>", "<li><b>Cap</b> : finir <code>la **page**</code>\net la suite</li>", '<li class="deep">avec <em>soin</em></li>', '<li class="num">2. deuxième</li>',
                   "<h3>Règles</h3><p>Une ligne\net la suivante</p>", "<blockquote>dit ainsi</blockquote>", "<pre>&lt;b&gt;x&lt;/b&gt; **brut**</pre>"):
        assert wanted in page, page


def test_nothing_of_the_text_is_live():
    page = prose('<script>x</script> **<img src=x onerror=y>** [ici](javascript:alert(1)) ![vu](https://exemple.fr/i.png) [a" onclick="b](https://exemple.fr)\n- <a href="x">y</a>\n# <i>z</i>\n> <u>w</u>\n`<s>`')
    for live in ("<script", "<img", "<a ", "<i>", "<u>", "<s>", 'onclick="', "href=\""):
        assert live not in page, page
    assert "ici (javascript:alert(1)" in page and "vu (https://exemple.fr/i.png)" in page


def test_an_extract_has_no_marks():
    assert plain("# Titre\n\n- **Cap** : `x` et [doc](https://exemple.fr)\n## Suite\n---\nsnake_case, 2 * 3 * 4") == "Cap : x et doc\nSuite\nsnake_case, 2 * 3 * 4"


def test_marks_never_closed_stay_cheap():
    began = time.monotonic()
    for mark in ("**a", "*a ", "[a", "`a", "![](", "* ", "# "):
        prose(mark * 15_000)
        plain(mark * 15_000)
    assert time.monotonic() - began < 5
