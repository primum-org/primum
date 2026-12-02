// What each element type is called on the screen. A type this version has no name for is
// said as the file writes it.

import { t } from "@/i18n";

const NAMES: Record<string, () => string> = {
  digital_output: () => t("hardware.type_digital_output"),
  digital_input: () => t("hardware.type_digital_input"),
  pwm_output: () => t("hardware.type_pwm_output"),
  i2c_device: () => t("hardware.type_i2c_device"),
};

export const elementTypeName = (type: string): string => NAMES[type]?.() ?? type;

const RESERVED: Record<string, () => string> = {
  hat_eeprom: () => t("hardware.reserved_hat_eeprom"),
};

/** What a board keeps a pin for, in words; the profile's own word for a reason this
 * version has no name for. */
export const reservedName = (reason: string): string => RESERVED[reason]?.() ?? reason;
