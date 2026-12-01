// What each kind of project file is called on the screen.

import type { Kind } from "@/files";
import { t } from "@/i18n";

const NAMES: Record<Kind, () => string> = {
  hardware: () => t("files.kind_hardware"),
  variables: () => t("files.kind_variables"),
  sequence: () => t("files.kind_sequence"),
  event: () => t("files.kind_event"),
  schedule: () => t("files.kind_schedule"),
  automation: () => t("files.kind_automation"),
};

export const kindName = (kind: Kind | null): string => (kind === null ? t("files.kind_other") : NAMES[kind]());
