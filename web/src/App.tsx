import { useEffect, useState } from "react";

type Status = "loading" | "ok" | "error";

const API_URL = import.meta.env.VITE_API_URL ?? "/api";

export default function App() {
  const [status, setStatus] = useState<Status>("loading");

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API_URL}/health`, { signal: controller.signal })
      .then((res) => setStatus(res.ok ? "ok" : "error"))
      .catch((err: unknown) => {
        if (!(err instanceof DOMException && err.name === "AbortError")) setStatus("error");
      });
    return () => controller.abort();
  }, []);

  return (
    <main>
      <h1>TaxWise NG</h1>
      <p>API status: {status}</p>
    </main>
  );
}
