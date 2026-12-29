import { createRoot } from "react-dom/client";
import { GlidePillTabs } from "@/components/ui/microkit-glide-pill-tabs";

// Flask owns the route list and access checks. Keep links usable if the bundle fails.
const host = document.querySelector<HTMLElement>("[data-order-tabs]");
if (host && "ResizeObserver" in window) {
  const links = Array.from(host.querySelectorAll<HTMLAnchorElement>("a[data-key]"));
  const items = links.map(a => ({key:a.dataset.key!, label:a.textContent!.trim(), href:a.getAttribute("href")!}));
  const current = links.find(a => a.hasAttribute("aria-current"));
  if (items.length && current) {
    const storageKey = "saiko-order-glide";
    let resumeFrom;
    try {
      const previous = JSON.parse(sessionStorage.getItem(storageKey) || "null");
      sessionStorage.removeItem(storageKey);
      if (previous?.to === current.dataset.key && items.some(item => item.key === previous.key)) {
        resumeFrom = previous;
      }
    } catch { /* Storage can be disabled. */ }
    const remember = (to: string) => {
      try {
        sessionStorage.setItem(storageKey,JSON.stringify({key:current.dataset.key,to,time:Date.now()}));
      } catch { /* Normal navigation still works. */ }
    };
    createRoot(host).render(
      <GlidePillTabs items={items} initialKey={current.dataset.key} label="Order workspace"
        onChange={remember} resumeFrom={resumeFrom} />
    );
  }
}
