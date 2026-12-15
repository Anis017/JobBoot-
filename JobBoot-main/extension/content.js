function setNativeValue(el, value) {
  if (!el || value === undefined || value === null) return false;
  const proto =
    el.tagName === "TEXTAREA"
      ? window.HTMLTextAreaElement.prototype
      : el.tagName === "SELECT"
      ? window.HTMLSelectElement.prototype
      : window.HTMLInputElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
  if (descriptor && descriptor.set) {
    descriptor.set.call(el, String(value));
  } else {
    el.value = String(value);
  }
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return true;
}

function getFieldLabel(el) {
  if (el.id) {
    const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
    if (lbl?.innerText) return lbl.innerText.trim();
  }
  const parentLabel = el.closest("label");
  if (parentLabel?.innerText) return parentLabel.innerText.trim();
  return (
    el.getAttribute("aria-label") ||
    el.getAttribute("placeholder") ||
    el.getAttribute("name") ||
    ""
  ).trim();
}

function detectPageMeta() {
  const h1 = document.querySelector("h1")?.innerText?.trim() || document.title || "";
  const companyEl = document.querySelector(
    "[data-qa='company-name'], .company-name, .topcard__org-name-link, [class*='company']"
  );
  const company = companyEl?.innerText?.trim() || "";
  const descEl = document.querySelector(
    "[class*='description'], .posting-requirements, #content, main"
  );
  const description = (descEl?.innerText || "").slice(0, 2000);
  return { job_title: h1, company, description, page_url: window.location.href };
}

function detectCaptcha() {
  return Boolean(
    document.querySelector(
      "iframe[src*='recaptcha'], iframe[src*='hcaptcha'], iframe[src*='turnstile'], .cf-turnstile, .g-recaptcha"
    )
  );
}

function mapDirectField(labelLower, autofill) {
  if (/first.?name|pr[eé]nom/.test(labelLower)) return autofill.first_name;
  if (/last.?name|nom de famille|family.?name|\bnom\b/.test(labelLower)) return autofill.last_name;
  if (/full.?name|nom complet/.test(labelLower)) return autofill.full_name;
  if (/e-?mail|courriel/.test(labelLower)) return autofill.email;
  if (/phone|t[eé]l[eé]phone|mobile/.test(labelLower)) return autofill.phone;
  if (/linkedin/.test(labelLower)) return autofill.linkedin_url;
  if (/portfolio|website|site web|github/.test(labelLower)) return autofill.portfolio_url;
  if (/city|ville|location|localisation|adresse/.test(labelLower)) return autofill.location;
  if (/school|[eé]cole|universit/.test(labelLower)) return autofill.school;
  return null;
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "GET_META") {
    sendResponse({
      meta: detectPageMeta(),
      hasCaptcha: detectCaptcha(),
    });
    return false;
  }

  if (msg?.type === "AUTOFILL_PAGE") {
    (async () => {
      const autofill = msg.autofill || {};
      const meta = detectPageMeta();
      const inputs = Array.from(
        document.querySelectorAll("input:not([type='hidden']):not([type='file']):not([type='submit']), textarea")
      ).filter((el) => el.offsetParent !== null && !el.disabled && !el.readOnly);

      let filledCount = 0;
      const aiTargets = [];

      for (const el of inputs) {
        if (el.value && el.value.trim().length > 0) continue;
        const label = getFieldLabel(el);
        if (!label) continue;
        const direct = mapDirectField(label.toLowerCase(), autofill);
        if (direct) {
          if (setNativeValue(el, direct)) filledCount += 1;
        } else if (el.tagName === "TEXTAREA" || label.length > 14) {
          aiTargets.push({ el, label });
        }
      }

      let aiUsed = false;
      if (aiTargets.length > 0) {
        const resp = await new Promise((resolve) => {
          chrome.runtime.sendMessage(
            {
              type: "API_REQUEST",
              method: "POST",
              path: "/api/extension/autofill-answers",
              body: {
                page_url: meta.page_url,
                job_title: meta.job_title,
                company: meta.company,
                description: meta.description,
                fields: aiTargets.map((t) => t.label),
                lang: "fr",
              },
            },
            resolve
          );
        });

        if (resp?.ok) {
          aiUsed = true;
          const answers = resp.data?.answers || {};
          for (const item of aiTargets) {
            const ans = answers[item.label] || resp.data?.cover_letter;
            if (ans && setNativeValue(item.el, ans)) {
              filledCount += 1;
            }
          }
        }
      }

      sendResponse({
        ok: true,
        filledCount,
        aiUsed,
        hasCaptcha: detectCaptcha(),
        meta,
      });
    })();
    return true;
  }
});
