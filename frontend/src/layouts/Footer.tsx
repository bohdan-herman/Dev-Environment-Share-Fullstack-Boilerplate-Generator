export const REPOSITORY_URL =
  'https://github.com/bohdan-herman/Dev-Environment-Share-Fullstack-Boilerplate-Generator'

/** Patička s informací o projektu. */
export function Footer() {
  return (
    <footer className="border-border/60 bg-surface/60 mt-auto border-t backdrop-blur">
      <div className="text-fg-subtle mx-auto flex max-w-6xl flex-col gap-1 px-4 py-6 text-sm sm:flex-row sm:justify-between">
        <p>© 2026 Dev Environment Share · studentský projekt STP</p>
        <a
          href={REPOSITORY_URL}
          target="_blank"
          rel="noopener noreferrer"
          className="text-link hover:underline"
        >
          Zdrojový kód na GitHubu ↗
        </a>
      </div>
    </footer>
  )
}
