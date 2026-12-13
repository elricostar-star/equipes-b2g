// Mode hors-ligne : l'appli s'ouvre toujours, les données sont celles du dernier chargement réussi.
const VERSION = "v4";
const COQUILLE = ["./", "index.html", "manifest.webmanifest", "icone.svg"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(COQUILLE)));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((cles) => Promise.all(cles.filter((c) => c !== VERSION).map((c) => caches.delete(c))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  const estDonnee = url.pathname.endsWith("data.json");
  // Données : réseau d'abord, cache en secours. Reste de l'appli : cache d'abord, mis à jour en arrière-plan.
  if (estDonnee) {
    e.respondWith(
      fetch(e.request)
        .then((rep) => {
          const copie = rep.clone();
          caches.open(VERSION).then((c) => c.put("data.json", copie));
          return rep;
        })
        .catch(() =>
          caches.match("data.json").then((enCache) => {
            if (!enCache) return Response.error();
            const entetes = new Headers(enCache.headers);
            entetes.set("X-Hors-Ligne", "1");
            return new Response(enCache.body, { status: 200, headers: entetes });
          })
        )
    );
  } else {
    e.respondWith(
      caches.match(e.request).then((enCache) => {
        const reseau = fetch(e.request)
          .then((rep) => {
            const copie = rep.clone();
            caches.open(VERSION).then((c) => c.put(e.request, copie));
            return rep;
          })
          .catch(() => enCache);
        return enCache || reseau;
      })
    );
  }
});
