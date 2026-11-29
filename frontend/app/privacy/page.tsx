import Link from "next/link";
import { Wordmark } from "@/components/wordmark";

export const metadata = { title: "Privacy and data · WattScore" };

export default function Privacy() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-10">
      <Link href="/" aria-label="WattScore home">
        <Wordmark />
      </Link>
      <h1 className="mt-8 text-h1">Privacy and data</h1>
      <p className="mt-2 text-ink-2">WattScore is a hackathon prototype. Here is exactly what happens to the records you add.</p>
      <div className="mt-8 space-y-6">
        <section>
          <h2 className="text-h3">What is sent to an AI service</h2>
          <p className="mt-1 text-ink-2">
            When you upload a receipt, ledger photo or bank alert, the image is sent to an AI vision service to read the
            date, litres, price and amounts. That service runs outside Nigeria. You must confirm you have the right to
            share the record before anything is uploaded.
          </p>
        </section>
        <section>
          <h2 className="text-h3">What we keep</h2>
          <p className="mt-1 text-ink-2">
            Uploaded images are held in memory only while they are read, then discarded. Only the numbers you confirm are
            kept, and only until the server restarts. Account numbers are masked to their last four digits.
          </p>
        </section>
        <section>
          <h2 className="text-h3">What we never do</h2>
          <p className="mt-1 text-ink-2">
            We don&apos;t pool prices or records across businesses, and our logs carry no names, phone numbers or account
            numbers. WattScore flags patterns, not people, and doesn&apos;t approve loans or move money.
          </p>
        </section>
        <section>
          <h2 className="text-h3">Demo data</h2>
          <p className="mt-1 text-ink-2">The three demo businesses and their records are synthetic, generated for this prototype.</p>
        </section>
      </div>
    </main>
  );
}
