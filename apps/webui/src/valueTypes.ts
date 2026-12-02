// What each type of a variable or a constant is called on the screen.

import { t } from "@/i18n";
import type { ValueType } from "@/variables";

const NAMES: Record<ValueType, () => string> = {
  number: () => t("editor.type_number"),
  integer: () => t("editor.type_integer"),
  boolean: () => t("editor.type_boolean"),
  text: () => t("editor.type_text"),
};

export const typeName = (type: ValueType): string => NAMES[type]();
