const apiUrlInput = document.getElementById("apiUrl");
const extKeyInput = document.getElementById("extKey");
const saveCfgBtn = document.getElementById("saveCfg");
const fillBtn = document.getElementById("fillBtn");
const logBtn = document.getElementById("logBtn");
const accountBox = document.getElementById("accountBox");
const accountInfo = document.getElementById("accountInfo");
const appliedBadge = document.getElementById("appliedBadge");
const statusMsg = document.getElementById("statusMsg");

let cachedAutofill = null;
let cachedMeta = null;

function showStatus(text, kind = "ok") {
  statusMsg.textContent = text;
  statusMsg.className = `status ${kind}`;
}

function apiCall(path, method = "GET", body = null, overrides = {}) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(
      { type: "API_REQUEST", path, method, body, ...overrides },
      resolve
    );
  });
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function refreshStatus() {
  const { apiUrl, extKey } = await chrome.storage.local.get(["apiUrl", "extKey"]);
  apiUrlInput.value = apiUrl || "http://localhost:8000";
  extKeyInput.value = extKey || "";
  if (!extKey) return;

  const res = await apiCall("/api/extension/profile");
  if (!res?.ok) {
    accountBox.style.display = "none";
    showStatus(res?.data?.detail || "Unable to connect to backend", "err");
    return;
  }

  cachedAutofill = res.data.autofill;
  const user = res.data.user;
  accountBox.style.display = "block";
  accountInfo.textContent = `${user.full_name || user.email} (${
    user.is_owner ? "Owner Free Unlimited" : user.plan.toUpperCase()
  })`;

  const tab = await getActiveTab();
  if (tab?.id && tab?.url) {
    const check = await apiCall(
      `/api/extension/check-applied?url=${encodeURIComponent(tab.url)}`
    );
    if (check?.ok && check.data.already_applied) {
      appliedBadge.textContent = `Already in tracker (${check.data.status})`;
      appliedBadge.style.color = "#b45309";
    } else {
      appliedBadge.textContent = "Not applied yet";
    }
    chrome.tabs.sendMessage(tab.id, { type: "GET_META" }, (metaResp) => {
      if (!chrome.runtime.lastError && metaResp?.meta) {
        cachedMeta = metaResp.meta;
        if (metaResp.hasCaptcha) {
          showStatus("CAPTCHA detected — please complete it manually before submitting.", "warn");
        }
      }
    });
  }
}

saveCfgBtn.addEventListener("click", async () => {
  const apiUrl = apiUrlInput.value.trim() || "http://localhost:8000";
  const extKey = extKeyInput.value.trim();
  await chrome.storage.local.set({ apiUrl, extKey });
  showStatus("Saved. Connecting...", "ok");
  await refreshStatus();
});

fillBtn.addEventListener("click", async () => {
  if (!cachedAutofill) {
    await refreshStatus();
    if (!cachedAutofill) return;
  }
  const tab = await getActiveTab();
  if (!tab?.id) return;

  chrome.tabs.sendMessage(
    tab.id,
    { type: "AUTOFILL_PAGE", autofill: cachedAutofill },
    (resp) => {
      if (chrome.runtime.lastError || !resp?.ok) {
        showStatus("Open a supported ATS page (Lever, Greenhouse, Ashby, WTTJ, LinkedIn).", "err");
        return;
      }
      cachedMeta = resp.meta || cachedMeta;
      const captchaNote = resp.hasCaptcha ? " Solve CAPTCHA before clicking Submit." : "";
      showStatus(
        `Filled ${resp.filledCount} field(s)${resp.aiUsed ? " (with AI answers)" : ""}.${captchaNote}`,
        resp.hasCaptcha ? "warn" : "ok"
      );
    }
  );
});

logBtn.addEventListener("click", async () => {
  const tab = await getActiveTab();
  const meta = cachedMeta || {
    page_url: tab?.url || "",
    job_title: tab?.title || "External Application",
    company: "",
  };
  const res = await apiCall("/api/extension/log-application", "POST", {
    page_url: meta.page_url,
    job_title: meta.job_title,
    company: meta.company,
    channel: "extension",
    status: "applied",
  });
  if (res?.ok) {
    showStatus("Logged to your JobBoot Application Tracker!", "ok");
    await refreshStatus();
  } else {
    showStatus(res?.data?.detail || "Failed to log application", "err");
  }
});

refreshStatus();
