import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useEffect, useRef } from "react";
import { cn } from "@/lib/utils";

const links = [
  { to: "/", label: "Ask", end: true },
  { to: "/calculator", label: "Calculator", end: false },
  { to: "/sources", label: "Sources", end: false },
  { to: "/about", label: "About", end: false },
];

export default function Layout() {
  const { pathname } = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  // Compared with the previous path rather than a "first render" flag, which StrictMode's
  // double-run of effects would defeat and steal focus from the skip link on page load.
  const previousPath = useRef(pathname);

  useEffect(() => {
    if (previousPath.current === pathname) return;
    previousPath.current = pathname;
    document.title = "TaxWise NG";
    mainRef.current?.focus({ preventScroll: true });
  }, [pathname]);

  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-md focus:bg-primary focus:px-4 focus:py-2 focus:text-primary-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2"
      >
        Skip to content
      </a>
      <header className="border-b">
        <div className="container flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
          <NavLink to="/" className="rounded-sm text-lg font-bold tracking-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2">
            TaxWise NG
          </NavLink>
          <nav aria-label="Main">
            <ul className="-mx-2 flex flex-wrap gap-1">
              {links.map((l) => (
                <li key={l.to}>
                  <NavLink
                    to={l.to}
                    end={l.end}
                    className={({ isActive }) =>
                      cn(
                        "inline-block rounded-md px-3 py-2 text-sm font-medium hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        isActive && "bg-primary text-primary-foreground hover:bg-primary",
                      )
                    }
                  >
                    {l.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>
      <main id="main" ref={mainRef} tabIndex={-1} className="container flex-1 py-6 focus:outline-none">
        <Outlet />
      </main>
      <footer className="border-t">
        <p className="container py-4 text-sm text-muted-foreground">General information, not professional tax advice.</p>
      </footer>
    </div>
  );
}
