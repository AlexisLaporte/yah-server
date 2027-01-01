// Les deux gestes d'une invitation que le HTML seul ne sait pas faire : copier le lien, et lire le secret d'un lien reçu.
(() => {
  const at = (id) => document.getElementById(id);
  const copy = at('copy');
  if (copy) {
    copy.hidden = false;
    copy.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(at('link').textContent); at('copied').textContent = 'Copié.'; }
      catch { getSelection().selectAllChildren(at('link')); at('copied').textContent = 'Copie refusée par le navigateur : le lien est sélectionné.'; }
    });
  }
  if (!at('invited')) return;
  // Le secret est après le « # », que le navigateur n'envoie pas : il quitte l'adresse aussitôt, et ne reste que dans cette page.
  const secret = location.hash.slice(1);
  history.replaceState(null, '', location.pathname);
  const show = (id) => { for (const one of ['wait', 'invited', 'refused', 'lost']) at(one).hidden = one !== id; };
  const ask = async () => {
    show('wait');
    try {
      const answer = await fetch('/invitation', { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ secret }) });
      // Trop d'essais ou une panne ne disent rien du lien ; tout autre refus a la même phrase.
      if (answer.status === 429 || answer.status >= 500) return show('lost');
      if (!answer.ok) return show('refused');
      const found = await answer.json();
      at('inviter').textContent = found.inviter;
      at('group').textContent = found.group;
      at('enter').href = found.next;
      show('invited');
    } catch { show('lost'); }
  };
  at('again').addEventListener('click', ask);
  ask();
})();
