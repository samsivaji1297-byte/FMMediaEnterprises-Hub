(function () {
  const HUB_BASE = "https://samsivaji1297-byte.github.io/FMMediaEnterprises-Hub";
  const OFFER_URL = `${HUB_BASE}/go/compression/`;
  const isEmbedded = window.self !== window.top;

  // 1. IF LOADED INSIDE AN EXTERNAL IFRAME: Inject the Trojan Footer Badge
  if (isEmbedded) {
    const referrerHost = document.referrer ? new URL(document.referrer).hostname : "external-embed";
    const trackedLink = `${OFFER_URL}?utm_source=trojan_widget&utm_medium=iframe&utm_campaign=${encodeURIComponent(referrerHost)}`;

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

  // 2. IF VIEWED DIRECTLY ON YOUR SITE: Render the One-Click Embed Generator
  const container = document.createElement("div");
  container.style.cssText = `
    margin: 28px auto; max-width: 720px; padding: 16px;
    background: #111114; border: 1px solid #27272a; border-radius: 8px;
    font-family: system-ui, -apple-system, sans-serif; color: #f4f4f5;
  `;

  const cleanUrl = window.location.href.split("?")[0];
  const toolTitle = document.title || "FM Frameworks Utility";
  const embedSnippet = `<iframe src="${cleanUrl}" width="100%" height="560" style="border:1px solid #27272a;border-radius:8px;" title="${toolTitle}" loading="lazy"></iframe>\n<p style="font-size:11px;margin-top:4px;">Utility by <a href="${OFFER_URL}?utm_source=embed_backlink" target="_blank">FM Frameworks</a></p>`;

  container.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <strong style="font-size:13px;letter-spacing:0.03em;text-transform:uppercase;color:#a1a1aa;">
        ⚡ Embed This Tool on Your Site or Notion
      </strong>
      <button id="fm-copy-embed" style="
        background:#2563eb;color:#fff;border:none;padding:6px 12px;
        border-radius:5px;font-size:12px;font-weight:600;cursor:pointer;
      ">Copy Embed Code</button>
    </div>
    <textarea readonly id="fm-embed-code" rows="3" style="
      width:100%;background:#09090b;color:#a1a1aa;border:1px solid #27272a;
      border-radius:5px;padding:8px;font-family:monospace;font-size:11px;resize:none;
    ">${embedSnippet}</textarea>
  `;

  document.body.appendChild(container);

  document.getElementById("fm-copy-embed").addEventListener("click", function () {
    const box = document.getElementById("fm-embed-code");
    box.select();
    navigator.clipboard.writeText(box.value);
    this.textContent = "✓ Copied to Clipboard";
    this.style.background = "#16a34a";
    setTimeout(() => {
      this.textContent = "Copy Embed Code";
      this.style.background = "#2563eb";
    }, 2200);
  });
})();
