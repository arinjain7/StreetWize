(function () {
  try {
    const { hostname, port } = location;
    // Default to same-origin in production or when backend serves the UI.
    // Use localhost backend only when running the UI from a different dev server.
    const isLocalHost = hostname === "localhost" || hostname === "127.0.0.1";
    const servedByBackend = port === "8000" || port === "8001";
    window.API_BASE = (!isLocalHost || servedByBackend) ? "/api" : "http://127.0.0.1:8000/api";
  } catch {
    window.API_BASE = "http://127.0.0.1:8000/api";
  }
  window.setFlash = function (message, isError) {
    try { sessionStorage.setItem("flash", JSON.stringify({ message, isError: !!isError })); } catch {}
  };
  window.consumeFlash = function (showToast) {
    try {
      const raw = sessionStorage.getItem("flash");
      if (!raw) return;
      sessionStorage.removeItem("flash");
      const f = JSON.parse(raw);
      if (f && f.message && typeof showToast === "function") {
        showToast(f.message, !!f.isError);
      }
    } catch {}
  };
})(); 

