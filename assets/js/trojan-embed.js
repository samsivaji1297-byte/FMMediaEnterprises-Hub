(function () {
  const HUB_BASE = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub";
  const OFFER_URL = `${HUB_BASE}/go/compression/`;
  const PARTNERS_URL = `${HUB_BASE}/partners/`;
  const isEmbedded = window.self !== window.top;

  function getAffiliateId() {
    const params = new URLSearchParams(window.location.search);
    const fromQuery = params.get("aff") || params.get("a") || "";
    if (fromQuery.trim()) return fromQuery.trim();
    const scriptTag = document.querySelector("script[src*='trojan-embed.js'][data-aff]");
    return scriptTag ? scriptTag.dataset.aff.trim() : "";
  }

  function buildOfferLink(utmParams, affId) {
    const query = new URLSearchParams(utmParams);
    if (affId) {
      query.set("a", affId);
    }
    return `${OFFER_URL}?${query.toString()}`;
  }

  // 1. IF LOADED INSIDE AN EXTERNAL IFRAME: Inject the Trojan Footer Badge (+ Affiliate Attribution)
  if (isEmbedded) {
    let referrerHost = "external-embed";
    try {
      if (document.referrer) {
        referrerHost = new URL(document.referrer).hostname || "external-embed";
      }
    } catch (_) {}

    const affId = getAffiliateId();
    const trackedLink = buildOfferLink(
      {
        utm_source: "trojan_widget",
        utm_medium: "iframe",
        utm_campaign: referrerHost
      },
      affId
    );

    const badge = document.createElement("div");
    badge.style.cssText = `
      position: fixed; bottom: 0; left: 0; right: 0;
      background: #0a0a0c; color: #e4e4e7; border-top: 1px solid #27272a;
      padding: 8px 14px; font-family: system-ui, -apple-system, sans-serif;
      font-size: 12px; display: flex; justify-content: space-between;
      align-items: center; z-index: 999999;
    `;
    badge.innerHTML = `
      <span>⚡ Powered by <strong>FM Frameworks</strong></span>
      <a href="${trackedLink}" target="_blank" rel="noopener" style="
        background: #ffffff; color: #09090b; text-decoration: none;
        padding: 4px 10px; border-radius: 4px; font-weight: 700; font-size: 11px;
      ">Build Yours in 90 Mins →</a>
    `;
    document.body.style.paddingBottom = "42px";
    document.body.appendChild(badge);
    return;
  }

  // 2. IF VIEWED DIRECTLY ON YOUR SITE: Render the One-Click Affiliate Embed Generator
  const container = document.createElement("div");
  container.style.cssText = `
    margin: 28px auto; max-width: 720px; padding: 16px;
    background: #111114; border: 1px solid #27272a; border-radius: 8px;
    font-family: system-ui, -apple-system, sans-serif; color: #f4f4f5;
  `;

  const cleanUrl = window.location.href.split("?")[0];
  const toolTitle = (document.title || "FM Frameworks Utility").replace(/"/g, "&quot;");

  function generateSnippet(affId) {
    const cleanAff = (affId || "").trim();
    const iframeSrc = cleanAff ? `${cleanUrl}?aff=${encodeURIComponent(cleanAff)}` : cleanUrl;
    const backlinkHref = buildOfferLink({ utm_source: "embed_backlink" }, cleanAff);
    return `<iframe src="${iframeSrc}" width="100%" height="560" style="border:1px solid #27272a;border-radius:8px;" title="${toolTitle}" loading="lazy"></iframe>\n<p style="font-size:11px;margin-top:4px;">Utility by <a href="${backlinkHref}" target="_blank" rel="noopener">FM Frameworks</a></p>`;
  }

  container.innerHTML = `
    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
      <strong style="font-size:13px;letter-spacing:0.03em;text-transform:uppercase;color:#a1a1aa;">
        ⚡ Embed This Tool & Earn Commissions
      </strong>
      <a href="${PARTNERS_URL}" target="_blank" rel="noopener" style="
        font-size:11px;color:#38bdf8;text-decoration:none;font-weight:600;
      ">Get Your Affiliate ID →</a>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
      <input type="text" id="fm-aff-input" placeholder="Optional: Your Gumroad Affiliate ID (e.g. alex123)" style="
        flex:1;min-width:220px;background:#09090b;color:#f4f4f5;border:1px solid #27272a;
        border-radius:5px;padding:6px 10px;font-size:12px;outline:none;
      " />
      <button id="fm-copy-embed" style="
        background:#2563eb;color:#fff;border:none;padding:6px 14px;
        border-radius:5px;font-size:12px;font-weight:600;cursor:pointer;
      ">Copy Embed Code</button>
    </div>
    <textarea readonly id="fm-embed-code" rows="3" style="
      width:100%;background:#09090b;color:#a1a1aa;border:1px solid #27272a;
      border-radius:5px;padding:8px;font-family:monospace;font-size:11px;resize:none;
    ">${generateSnippet("")}</textarea>
  `;

  document.body.appendChild(container);

  const affInput = document.getElementById("fm-aff-input");
  const codeBox = document.getElementById("fm-embed-code");

  affInput.addEventListener("input", function () {
    codeBox.value = generateSnippet(this.value);
  });

  document.getElementById("fm-copy-embed").addEventListener("click", function () {
    codeBox.select();
    navigator.clipboard.writeText(codeBox.value);
    this.textContent = "✓ Copied to Clipboard";
    this.style.background = "#16a34a";
    setTimeout(() => {
      this.textContent = "Copy Embed Code";
      this.style.background = "#2563eb";
    }, 2200);
  });
})();
