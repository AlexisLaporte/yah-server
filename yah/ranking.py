"""Les rangs non denses d'une suite ordonnée (rôles d'un groupe, file d'un acteur) : ranger un élément entre
deux autres ne touche en général que le sien."""

# L'écart entre deux rangs neufs.
GAP = 1024


def slot(ranks: list[int], at: int) -> tuple[int, list[int] | None]:
    """Le rang d'un élément placé à la position `at` parmi les autres, dont `ranks` sont les rangs
    croissants ; et les nouveaux rangs de ces autres s'il n'y avait plus d'écart, None sinon."""
    if not ranks:
        return GAP, None
    if at == 0:
        return ranks[0] - GAP, None
    if at == len(ranks):
        return ranks[-1] + GAP, None
    low, high = ranks[at - 1], ranks[at]
    if high - low > 1:
        return (low + high) // 2, None
    return (at + 1) * GAP, [(i + 1 + (i >= at)) * GAP for i in range(len(ranks))]
