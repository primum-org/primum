// What the days, the sources of an event and the things an automation does are called on
// the screen.

import type { ActionKind, Day, Source, Trigger } from "@/automations";
import { t } from "@/i18n";

const DAY_NAMES: Record<Day, () => string> = {
  mon: () => t("automations.day_mon"),
  tue: () => t("automations.day_tue"),
  wed: () => t("automations.day_wed"),
  thu: () => t("automations.day_thu"),
  fri: () => t("automations.day_fri"),
  sat: () => t("automations.day_sat"),
  sun: () => t("automations.day_sun"),
};
const SOURCE_NAMES: Record<Source, () => string> = {
  element: () => t("automations.source_element"),
  ui: () => t("automations.source_ui"),
  api: () => t("automations.source_api"),
};
const TRIGGER_NAMES: Record<Trigger, () => string> = {
  on: () => t("automations.trigger_on"),
  off: () => t("automations.trigger_off"),
};
const ACTION_NAMES: Record<ActionKind, () => string> = {
  start_sequence: () => t("automations.action_start_sequence"),
  stop_sequence: () => t("automations.action_stop_sequence"),
  set_variable: () => t("automations.action_set_variable"),
  increment_variable: () => t("automations.action_increment_variable"),
};

export const dayName = (day: Day): string => DAY_NAMES[day]();
export const sourceName = (source: Source): string => SOURCE_NAMES[source]();
export const triggerName = (trigger: Trigger): string => TRIGGER_NAMES[trigger]();
export const actionName = (kind: ActionKind): string => ACTION_NAMES[kind]();
