// Le seul script des pages de yah : il enregistre le service worker,
// et, sur /reglages, inscrit ou retire cet appareil des notifications. Tout le reste se fait sans script.
(() => {
  if (!('serviceWorker' in navigator)) return;
  navigator.serviceWorker.register('/sw.js');
  const box = document.getElementById('push');
  if (!box) return;
  const state = document.getElementById('push-state');
  const on = document.getElementById('push-on');
  const test = document.getElementById('push-test');
  const off = document.getElementById('push-off');
  const say = (text) => { state.textContent = text; };
  box.hidden = false;
  if (!box.dataset.key) { say('Les notifications ne sont pas encore configurées sur le serveur.'); return; }
  if (!('PushManager' in window) || !('Notification' in window)) {
    say("Ce navigateur ne reçoit pas de notifications. Sur iPhone : ajouter yah à l'écran d'accueil (Partager › Sur l'écran d'accueil), puis l'ouvrir de là.");
    return;
  }
  const bytes = (text) => {
    const raw = atob((text + '='.repeat((4 - (text.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from(raw, (c) => c.charCodeAt(0));
  };
  const post = async (path, body) => {
    const answer = await fetch(path, { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!answer.ok) throw new Error(`yah a répondu ${answer.status}`);
  };
  const current = async () => (await navigator.serviceWorker.ready).pushManager.getSubscription();
  const show = async () => {
    const subscription = await current();
    on.hidden = Boolean(subscription);
    test.hidden = off.hidden = !subscription;
    say(subscription ? 'Activées sur cet appareil : les demandes qui t’attendent y arrivent.'
      : Notification.permission === 'denied' ? 'Refusées dans ce navigateur : à rouvrir dans ses réglages du site.'
        : 'Coupées sur cet appareil.');
  };
  const guard = (work) => async () => {
    try { await work(); } catch (error) { say(`Échec : ${error.message}`); return; }
    await show();
  };
  on.addEventListener('click', guard(async () => {
    if (await Notification.requestPermission() !== 'granted') return;
    const registration = await navigator.serviceWorker.ready;
    const subscription = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(box.dataset.key) });
    await post('/push/subscriptions', { ...subscription.toJSON(), label: navigator.userAgent.slice(0, 200) });
  }));
  test.addEventListener('click', async () => {
    try { await post('/push/test', { endpoint: (await current()).endpoint }); say('Essai envoyé : il arrive dans quelques secondes.'); }
    catch (error) { say(`Échec : ${error.message}`); }
  });
  off.addEventListener('click', guard(async () => {
    const subscription = await current();
    if (!subscription) return;
    await post('/push/subscriptions/remove', { endpoint: subscription.endpoint });
    await subscription.unsubscribe();
  }));
  show();
})();
