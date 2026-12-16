self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  // Biarkan seluruh koneksi real-time Shiny & WebSocket langsung terhubung ke server
  return;
});