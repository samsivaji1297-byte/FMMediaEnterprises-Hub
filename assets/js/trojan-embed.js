(function () {
  const HUB_BASE = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub";
  const FLAGSHIP_URL = "https://fmframeworks.gumroad.com/l/CompressionSystem?wanted=true";
  const PARTNERS_URL = `${HUB_BASE}/partners/`;

  function buildAffiliateUrl(baseUrl, affId) {
    if (!affId) return baseUrl;
    const cleanId = encodeURIComponent(String(affId).trim());
    if (!cleanId) return baseUrl;
    const joiner = baseUrl.includes("?") ? "&" : "?";
    return `${baseUrl}${joiner}a=${cleanId}`;
  }

  function detectAffiliateId(hostEl) {
    if (hostEl && hostEl.dataset && hostEl.dataset.aff) {
      return hostEl.dataset.aff.trim();
    }
    const currentScript = document.currentScript;
    if (currentScript && currentScript.dataset && currentScript.dataset.aff) {
      return currentScript.dataset.aff.trim();
    }
    const scriptWithAff = document.querySelector("script[src*='trojan-embed.js'][data-aff]");
    return scriptWithAff ? scriptWithAff.dataset.aff.trim() : "";
  }

  function injectTrojanFooter(container, affId) {
    if (!container || container.querySelector(".fm-trojan-footer")) return;
    const ctaUrl = buildAffiliateUrl(FLAGSHIP_URL, affId);
    const footer = document.createElement("div");
    footer.className = "fm-trojan-footer";
    footer.style.cssText =
      "margin-top:14px;padding-top:10px;border-top:1px solid #27272a;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;font-family:system-ui,-apple-system,sans-serif;font-size:12px;color:#a1a1aa;";

    const leftLink = document.createElement("a");
    leftLink.href = HUB_BASE + "/";
    leftLink.target = "_blank";
    leftLink.rel = "noopener noreferrer";
    leftLink.textContent = "Powered by FM Frameworks";
    leftLink.style.cssText = "color:#a1a1aa;text-decoration:none;";

    const rightWrap = document.createElement("div");
    rightWrap.style.cssText = "display:flex;gap:12px;align-items:center;";

    const ctaLink = document.createElement("a");
    ctaLink.href = ctaUrl;
    ctaLink.target = "_blank";
    ctaLink.rel = "noopener noreferrer";
    ctaLink.textContent = "90-Min Compression System";
    ctaLink.style.cssText = "color:#38bdf8;text-decoration:none;font-weight:600;";

    const partnerLink = document.createElement("a");
    partnerLink.href = PARTNERS_URL;
    partnerLink.target = "_blank";
    partnerLink.rel = "noopener noreferrer";
    partnerLink.textContent = "Earn Commissions";
    partnerLink.style.cssText = "color:#a1a1aa;text-decoration:underline;";

    rightWrap.appendChild(ctaLink);
    rightWrap.appendChild(partnerLink);
    footer.appendChild(leftLink);
    footer.appendChild(rightWrap);
    container.appendChild(footer);
  }

  function initTrojanEmbeds() {
    const hosts = document.querySelectorAll("[data-fm-embed], .fm-embed-container, #fm-tool-embed");
    if (!hosts.length) {
      injectTrojanFooter(document.body, detectAffiliateId(null));
      return;
    }
    hosts.forEach((host) => {
      const affId = detectAffiliateId(host);
      injectTrojanFooter(host, affId);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initTrojanEmbeds);
  } else {
    initTrojanEmbeds();
  }
})();
