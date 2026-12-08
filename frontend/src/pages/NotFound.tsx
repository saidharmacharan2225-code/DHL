import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-md py-24 text-center">
      <p className="font-mono text-xs text-ink-400">404</p>
      <h1 className="mt-2 font-display text-2xl font-semibold tracking-[-0.03em]">This page does not exist</h1>
      <p className="mt-2 text-sm text-ink-500">The link may be old, or the record was removed.</p>
      <Link to="/" className="mt-6 inline-block rounded-lg bg-signal-700 px-4 py-2 text-sm font-medium text-white hover:bg-signal-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-signal-500 focus-visible:ring-offset-2 active:scale-[0.97]">
        Back to overview
      </Link>
    </div>
  );
}
