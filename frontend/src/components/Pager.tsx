const buttonClass =
  "min-h-10 rounded-md border border-line-strong bg-white px-4 text-sm font-medium text-ink hover:border-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed disabled:opacity-50";

export function Pager({
  page,
  count,
  pageSize = 25,
  onPage,
}: {
  page: number;
  count: number;
  pageSize?: number;
  onPage: (p: number) => void;
}) {
  if (count <= pageSize) return null;
  const pages = Math.ceil(count / pageSize);
  return (
    <nav aria-label="Páginas" className="flex items-center gap-4">
      <button type="button" className={buttonClass} disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Anterior
      </button>
      <span className="text-sm text-ink-soft">
        Página {page} de {pages}
      </span>
      <button type="button" className={buttonClass} disabled={page >= pages} onClick={() => onPage(page + 1)}>
        Próxima
      </button>
    </nav>
  );
}
