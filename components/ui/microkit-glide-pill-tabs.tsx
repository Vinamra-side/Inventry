"use client";

// Adapted from Glide Pill Tabs by @henriquegpb (Microkit).
import { useEffect, useLayoutEffect, useRef, useState, type MouseEvent } from "react";

const options = [
  { key: "all", label: "All" },
  { key: "music", label: "Music" },
  { key: "films", label: "Films" },
  { key: "books", label: "Books" },
];

type Option = { key: string; label: string; href?: string };
type Props = {
  items?: readonly Option[];
  initialKey?: string;
  label?: string;
  onChange?: (key: string) => void;
  resumeFrom?: { key: string; time: number };
};

export function GlidePillTabs({
  items = options, initialKey = items[0]?.key, label = "Categories", onChange, resumeFrom
}: Props = {}) {
  const [value, setValue] = useState(initialKey);
  const trackRef = useRef<HTMLDivElement>(null);
  const indicatorRef = useRef<HTMLSpanElement>(null);
  const glideRef = useRef<HTMLSpanElement>(null);
  const placedRef = useRef(false);
  const navigation = items.every(item => item.href);

  useLayoutEffect(() => {
    const track = trackRef.current;
    const indicator = indicatorRef.current;
    if (!track || !indicator) return;
    const tab = track.querySelector<HTMLElement>(`[data-key="${CSS.escape(value)}"]`);
    if (!tab) return;
    const place = (animate: boolean) => {
      if (!animate) indicator.style.transition = "none";
      indicator.style.transform = `translateX(${tab.offsetLeft}px)`;
      indicator.style.width = `${tab.offsetWidth}px`;
      indicator.dataset.visible = "";
      if (!animate) {
        void indicator.offsetWidth;
        indicator.style.transition = "";
      }
      const left = tab.offsetLeft - 24;
      const right = tab.offsetLeft + tab.offsetWidth + 24;
      const behavior = animate && !matchMedia("(prefers-reduced-motion: reduce)").matches ? "smooth" : "auto";
      if (left < track.scrollLeft) track.scrollTo({ left, behavior });
      else if (right > track.scrollLeft + track.clientWidth)
        track.scrollTo({ left: right - track.clientWidth, behavior });
    };

    place(placedRef.current);
    // A route change can replace the document partway through the slide.
    if (!placedRef.current && resumeFrom && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const elapsed = Date.now() - resumeFrom.time;
      const from = track.querySelector<HTMLElement>(`[data-key="${CSS.escape(resumeFrom.key)}"]`);
      if (from && from !== tab && elapsed >= 0 && elapsed < 380) {
        indicator.animate([
          {transform:`translateX(${from.offsetLeft}px)`, width:`${from.offsetWidth}px`},
          {transform:indicator.style.transform, width:indicator.style.width},
        ], {duration:380,delay:-elapsed,easing:"cubic-bezier(.32,.72,0,1)"});
      }
    }
    placedRef.current = true;
    // Observe label widths too, since fonts can change offsets on a fixed-width track.
    const nodes = [track, ...track.querySelectorAll<HTMLElement>("[data-pill-tab]")];
    const widths = () => nodes.map(node => node.offsetWidth).join(",");
    let last = widths();
    const observer = new ResizeObserver(() => {
      if (last === widths()) return;
      last = widths();
      place(false);
    });
    nodes.forEach(node => observer.observe(node));
    return () => observer.disconnect();
  }, [value, items, resumeFrom]);

  useEffect(() => {
    const track = trackRef.current;
    const glide = glideRef.current;
    if (!track || !glide) return;
    const controller = new AbortController();
    const { signal } = controller;
    let shown = false;
    const hide = () => {
      shown = false;
      delete glide.dataset.visible;
    };
    const place = (tab: HTMLElement) => {
      if (tab.hasAttribute("data-selected")) return hide();
      const bounds = track.getBoundingClientRect();
      const rect = tab.getBoundingClientRect();
      const x = rect.left - bounds.left + track.scrollLeft - track.clientLeft;
      const y = rect.top - bounds.top + track.scrollTop - track.clientTop;
      if (!shown) glide.style.transition = "opacity 180ms ease";
      glide.style.transform = `translate(${x}px, ${y}px)`;
      glide.style.width = `${rect.width}px`;
      glide.style.height = `${rect.height}px`;
      if (!shown) {
        void glide.offsetWidth;
        glide.style.transition = "";
        shown = true;
      }
      glide.dataset.visible = "";
    };
    for (const type of ["pointerover", "focusin"]) {
      track.addEventListener(type, event => {
        if (event instanceof PointerEvent && event.pointerType !== "mouse") return;
        const tab = event.target instanceof Element ? event.target.closest<HTMLElement>("[data-pill-tab]") : null;
        if (tab && track.contains(tab) && (type !== "focusin" || tab.matches(":focus-visible"))) place(tab);
      }, { signal });
    }
    track.addEventListener("pointerleave", hide, { signal });
    track.addEventListener("click", hide, { signal });
    track.addEventListener("focusout", event => {
      if (!(event.relatedTarget instanceof Node && track.contains(event.relatedTarget))) hide();
    }, { signal });
    window.addEventListener("resize", hide, { signal });
    window.addEventListener("pageshow", event => {
      if (event.persisted) { hide(); setValue(initialKey); }
    }, {signal});
    return () => controller.abort();
  }, [initialKey]);

  return (
    <div
      className="glide-track relative flex w-fit max-w-full gap-0.5 overflow-x-auto rounded-full border border-solid p-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      role={navigation ? "navigation" : "tablist"}
      aria-label={label}
      ref={trackRef}
      onKeyDown={event => {
        const tabs = [...event.currentTarget.querySelectorAll<HTMLElement>("[data-pill-tab]")];
        const index = tabs.indexOf(event.target as HTMLElement);
        if (index < 0) return;
        const next = { Home:0, End:tabs.length-1, ArrowRight:(index+1)%tabs.length,
          ArrowLeft:(index+tabs.length-1)%tabs.length }[event.key];
        if (next === undefined) return;
        event.preventDefault();
        tabs[next].focus();
        if (!navigation) tabs[next].click();
      }}
    >
      <span
        className="glide-hover pointer-events-none absolute left-0 top-0 z-0 block size-0 rounded-full opacity-0 transition-[transform,width,height,opacity] duration-300 ease-[cubic-bezier(.32,.72,0,1)] data-[visible]:opacity-100 motion-reduce:transition-none"
        ref={glideRef} aria-hidden="true"
      />
      <span
        className="glide-indicator pointer-events-none absolute inset-y-1 left-0 z-0 block w-0 rounded-full opacity-0 transition-[transform,width,opacity] duration-[380ms] ease-[cubic-bezier(.32,.72,0,1)] data-[visible]:opacity-100 motion-reduce:transition-none"
        ref={indicatorRef} aria-hidden="true"
      />
      {items.map(option => {
        const selected = value === option.key;
        const props = {
          className: "relative z-[1] m-0 flex h-[30px] shrink-0 cursor-pointer items-center justify-center whitespace-nowrap rounded-full border-0 bg-transparent px-[13px] text-[12px] font-medium leading-none transition-colors duration-[280ms] ease-[cubic-bezier(.4,0,.2,1)] motion-reduce:transition-none",
          "data-pill-tab": "",
          "data-key": option.key,
          "data-selected": selected || undefined,
          onClick: (event: MouseEvent) => {
            if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button) return;
            setValue(option.key);
            onChange?.(option.key);
          },
        };
        return option.href ? (
          <a key={option.key} {...props} href={option.href} aria-current={selected ? "page" : undefined}>{option.label}</a>
        ) : (
          <button key={option.key} {...props} type="button" role="tab"
            tabIndex={selected ? 0 : -1} aria-selected={selected}>{option.label}</button>
        );
      })}
    </div>
  );
}

export default GlidePillTabs;
