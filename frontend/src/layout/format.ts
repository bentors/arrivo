export const formatDateTime = (iso: string, timeZone: string) =>
  new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short", timeZone }).format(
    new Date(iso),
  );
