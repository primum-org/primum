// What a folder of a project is called on the screen.

import { partsOf, ROOT } from "@/files";
import { t } from "@/i18n";

/** A folder by its whole path, as a person reads it; the project's own by its word. */
export const folderLabel = (folder: string): string => (folder === ROOT ? t("folders.project") : partsOf(folder).join(" / "));
