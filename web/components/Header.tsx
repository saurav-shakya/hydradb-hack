import Link from "next/link";

export function Header({ workspace, name }: { workspace?: string; name?: string }) {
  return (
    <header className="border-b border-stone-300 bg-[#faf8f4]/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center gap-4 px-6 py-3">
        <Link href="/" className="font-serif text-xl font-bold tracking-tight text-stone-900">
          Wirepath
        </Link>
        {workspace && (
          <>
            <span className="text-stone-300">/</span>
            <Link href={`/w/${workspace}`} className="truncate text-sm font-medium text-stone-700 hover:text-stone-950">
              {name ?? workspace}
            </Link>
            <nav className="ml-auto flex gap-4 font-mono text-xs text-stone-500">
              <Link href={`/w/${workspace}`} className="hover:text-stone-900">ask</Link>
              <Link href={`/w/${workspace}/connect`} className="hover:text-stone-900">connect</Link>
            </nav>
          </>
        )}
        {!workspace && (
          <nav className="ml-auto flex gap-4 font-mono text-xs text-stone-500">
            <Link href="/w/news-2023" className="hover:text-stone-900">demo desk</Link>
            <Link href="/benchmark" className="hover:text-stone-900">benchmark</Link>
            <a href="https://github.com/saurav-shakya/hydradb-hack" className="hover:text-stone-900">github</a>
          </nav>
        )}
      </div>
    </header>
  );
}
