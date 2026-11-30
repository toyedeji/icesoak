import type { Metadata } from "next";
import Link from "next/link";
import { METROS } from "./data";
import { studiosForVertical, VERTICALS, type Vertical } from "./studios";
import { pageMetadata } from "./seo";

// Overview page for one modality: every metro that has at least one studio
// offering it, with the count its city page lists. The homepage "Browse by
// modality" tiles link here — before 2026-11-30 they deep-linked a single
// metro (both "Sauna" and "Infrared sauna" went to Dallas–Fort Worth), which
// told a visitor in Denver nothing and hid the other ten metros.

const BLURB: Record<Vertical, string> = {
  "cold-plunge": "Studios with cold-water immersion, usually 38–55°F.",
  sauna: "Studios with a traditional (Finnish) or infrared sauna.",
  "infrared-sauna": "Studios with infrared sauna cabins, typically 110–135°F.",
  "contrast-therapy": "Studios where you can alternate heat and cold in one visit.",
};

function rows(v: Vertical) {
  return METROS.map((m) => ({ m, n: studiosForVertical(m, v).length }))
    .filter((r) => r.n > 0)
    .sort((a, b) => b.n - a.n || a.m.name.localeCompare(b.m.name));
}

export function verticalIndexMetadata(v: Vertical): Metadata {
  const label = VERTICALS[v].label;
  const r = rows(v);
  const total = r.reduce((a, x) => a + x.n, 0);
  return pageMetadata({
    title: `${label} Studios by Metro`,
    description: `${total} ${VERTICALS[v].noun} studios across ${r.length} US metros. ${BLURB[v]} Pick a city to compare prices, temperatures and access.`,
    path: `/${v}/`,
    index: true,
  });
}

export function VerticalIndexPage({ v }: { v: Vertical }) {
  const label = VERTICALS[v].label;
  const r = rows(v);
  const total = r.reduce((a, x) => a + x.n, 0);
  return (
    <div className="wrap">
      <section className="section">
        <h1>{label} studios by metro</h1>
        <p className="lead">
          {BLURB[v]} {total} studios across {r.length} metros — pick a city.
        </p>
        <div className="tiles">
          {r.map(({ m, n }) => (
            <Link key={m.slug} className="tile" href={`/${v}/${m.slug}/`}>
              <strong>
                {m.name}, {m.state}
              </strong>
              <span className="tile__count">
                {n} {VERTICALS[v].noun} {n === 1 ? "studio" : "studios"}
              </span>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
