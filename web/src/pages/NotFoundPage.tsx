import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <div className="mx-auto max-w-2xl space-y-3">
      <h1 className="text-2xl font-bold tracking-tight">Page not found</h1>
      <p>That page does not exist.</p>
      <Link to="/" className="inline-block rounded-sm underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        Go to the Ask page
      </Link>
    </div>
  );
}
