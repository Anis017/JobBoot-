chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "API_REQUEST") {
    (async () => {
      try {
        const { apiUrl, extKey } = await chrome.storage.local.get(["apiUrl", "extKey"]);
        const base = (msg.apiUrl || apiUrl || "http://localhost:8000").replace(/\/+$/, "");
        const key = msg.extKey || extKey || "";

        const res = await fetch(`${base}${msg.path}`, {
          method: msg.method || "GET",
          headers: {
            "Content-Type": "application/json",
            "X-Extension-Key": key,
          },
          body: msg.body ? JSON.stringify(msg.body) : undefined,
        });

        const text = await res.text();
        let data = {};
        try {
          data = text ? JSON.parse(text) : {};
        } catch {
          data = { detail: text };
        }
        sendResponse({ ok: res.ok, status: res.status, data });
      } catch (err) {
        sendResponse({ ok: false, status: 0, data: { detail: String(err) } });
      }
    })();
    return true;
  }
});
