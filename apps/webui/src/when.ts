// A moment the board noted (ISO 8601, UTC), as the person's language and clock say it.

import { catalog } from "@/i18n";

export const when = (moment: string): string =>
  new Intl.DateTimeFormat(catalog().language, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(moment),
  );
