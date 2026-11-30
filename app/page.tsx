import Link from "next/link";
import { METROS, QUESTIONS } from "@/lib/data";
import { studiosInMetro, VERTICALS, type Vertical } from "@/lib/studios";

// Homepage / directory hub. Fully static, internally links the city <-> studio
// <-> guide silo so crawlers and AI engines can traverse the whole site.
export default function Home() {
  const featuredGuides = QUESTIONS.slice(0, 6);
  // Count what a visitor can actually find: unique studios that appear on at
  // least one of the metro's four modality pages. A studio offering cold
  // plunge AND sauna is counted once. Records with no known modality (the
  // scraper could not tell what they offer) are on no city page, so they are
  // not counted here either — the hero, the tiles and the city pages agree.
  const listed = (key: string) =>
    studiosInMetro(key).filter((s) =>
      (Object.keys(VERTICALS) as Vertical[]).some((v) => VERTICALS[v].predicate(s)),
    );
  const perMetro = METROS.map((m) => ({
    m,
    total: listed(m.metro).length,
    cold: studiosInMetro(m.metro).filter(VERTICALS["cold-plunge"].predicate).length,
  }));
  const studioCount = perMetro.reduce((a, x) => a + x.total, 0);

  return (
    <>
      <section className="hero">
        <div className="wrap">
          <h1>Find cold plunge, sauna &amp; contrast-therapy studios</h1>
          <p className="lead">
            IceSoak is a factual directory of {studioCount} recovery studios across{" "}
            {METROS.length} metros — with modalities and maps, and the date we
            last checked the studio&apos;s own website wherever we have done so.
            No hype, just the numbers you need to choose.
          </p>
          <div className="cta-row">
            <Link className="btn" href="/cold-plunge/">
              Browse cold plunge
            </Link>
            <Link className="btn btn--ghost" href="/guides/">
              Read the guides
            </Link>
          </div>
        </div>
      </section>

      <div className="wrap">
        <section className="section">
          <h2>Browse by metro</h2>
          <div className="tiles">
            {perMetro.map(({ m, total, cold }) => (
              // The tile shows the metro's unique studio total (these sum to
              // the hero number) and the cold-plunge count, which is exactly
              // what the destination /cold-plunge/<slug>/ page lists.
              <Link key={m.slug} className="tile" href={`/cold-plunge/${m.slug}/`}>
                <strong>
                  {m.name}, {m.state}
                </strong>
                <span className="tile__count">
                  {total} {total === 1 ? "studio" : "studios"} · {cold} with cold plunge
                </span>
                <span className="tile__blurb">{m.blurb}</span>
              </Link>
            ))}
          </div>
        </section>

        <section className="section">
          <h2>Browse by modality</h2>
          <div className="tiles">
            <ModalityTile
              emoji="🧊"
              href="/cold-plunge/"
              title="Cold plunge"
              sub="Cold-water immersion around 50°F"
            />
            <ModalityTile
              emoji="🌡️"
              href="/sauna/"
              title="Sauna"
              sub="Traditional and infrared heat"
            />
            <ModalityTile
              emoji="☀️"
              href="/infrared-sauna/"
              title="Infrared sauna"
              sub="Direct-heat sessions, 110–135°F"
            />
            <ModalityTile
              emoji="♨️"
              href="/contrast-therapy/"
              title="Contrast therapy"
              sub="Alternating heat and cold"
            />
          </div>
        </section>

        <section className="section">
          <h2>Popular guides</h2>
          <ul className="linklist">
            {featuredGuides.map((q) => (
              <li key={q.slug}>
                <Link href={`/guides/${q.slug}/`}>{q.question}</Link>
              </li>
            ))}
          </ul>
          <p>
            <Link href="/guides/">All guides →</Link>
          </p>
        </section>

        <section className="section">
          <h2>Compare</h2>
          <div className="tiles">
            <Link className="tile" href="/cold-plunge-vs-ice-bath/">
              <strong>Cold plunge vs ice bath</strong>
              <span>Temperature control, not different benefits</span>
            </Link>
            <Link className="tile" href="/infrared-vs-traditional-sauna/">
              <strong>Infrared vs traditional sauna</strong>
              <span>110–135°F vs 150–195°F</span>
            </Link>
          </div>
        </section>
      </div>
    </>
  );
}

function ModalityTile({
  href,
  title,
  sub,
  emoji,
}: {
  href: string;
  title: string;
  sub: string;
  emoji?: string;
}) {
  return (
    <Link className="tile" href={href}>
      {emoji && <span className="tile__emoji" aria-hidden="true">{emoji}</span>}
      <strong>{title}</strong>
      <span>{sub}</span>
    </Link>
  );
}
