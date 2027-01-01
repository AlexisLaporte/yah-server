"""Les secrets reconnus à leur nom : chaque valeur est fausse."""
import time

import pytest

from yah.mask import MASK, masked


@pytest.mark.parametrize("before, secret, after", [
    ("SCW_SECRET_KEY=", "11111111-2222-3333-4444-555555555555", ""),
    ("export SCW_SECRET_KEY='", "11111111-2222-3333-4444-555555555555", "'"),
    ("aws_secret_access_key = ", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLE", ""),
    ("AWS_ACCESS_KEY_ID: ", "EXEMPLE1234567890", ""),
    ('"client_secret": "', "abcdefgh12345678", '", "suite": 1'),
    ("private-key: ", "abcdefgh12345678", ""),
    ("DB_PASSWORD=", "p@ss@word1234", " autre"),
    ("Mot de passe : ", "azertyuiop", ""),
    ("postgres://yah:", "court", "@db/yah"),
    ("redis://:", "motdepasse", "@cache:6379"),
])
def test_a_value_is_known_by_its_name(before, secret, after):
    assert masked(f"{before}{secret}{after}") == f"{before}{MASK}{after}"


@pytest.mark.parametrize("prefix", ["re_Ab3dEf9h_", "whsec_", "npm_", "GOCSPX-", "ya29.", "SG." + "a" * 22 + "."])
def test_a_value_is_known_by_its_form(prefix):
    assert masked(f"la clé {prefix}{'x1Y2' * 8} est là") == f"la clé {MASK} est là"


@pytest.mark.parametrize("plain", [
    "Le token expire demain, pense au secret de la recette", "3 tests passés · tâche-suivante · https://github.com/a/b",
    "password: requis", "le mot de passe a changé", "http://localhost:5010/equipe", "commit abc1234 : la clé du rôle",
    "re_essai_de_nom_de_fonction_longue", "npm_config",
])
def test_ordinary_text_stays(plain):
    assert masked(plain) == plain


@pytest.mark.parametrize("piece", ["secret_", "token-", "://a:", "://:", "eyJaaaaaaaa-", "-----BEGIN ", "api_key", "password ", "bearer ", "re_Ab3dEf9h_", "SG.aaaaaaaaaaaaaaaaaaaa."])
def test_no_text_can_block_the_service(piece):
    text = piece * (240_000 // len(piece))
    start = time.monotonic()
    masked(text)
    assert time.monotonic() - start < 3
