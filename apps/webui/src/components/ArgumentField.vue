<script setup lang="ts">
// One parameter of a clip's action: where its value comes from, written here or taken
// from a name the sequence sees (a parameter of its own, a constant or a variable), and
// the field for a value written, of the kind the manifest says. The names are the ones
// the board gives with the project; one the clip takes that is not among them is shown
// as it is, and the project says what is wrong with it.
import { computed } from "vue";

import type { TakeableName } from "@/api/types";
import type { DriverParameter } from "@/generated/formats";
import { isStrayChoice } from "@/hardware";
import { t } from "@/i18n";
import { isType, type Value } from "@/project";
import { isOfAnotherKind } from "@/sequences";
import { typeName } from "@/valueTypes";

const props = defineProps<{
  parameter: DriverParameter;
  names: readonly TakeableName[];
  // The action needs it, and the form gives neither a value nor a name.
  lacking: boolean;
  disabled: boolean;
}>();
// Text is named first: a property that may be a yes or no reads an empty text as a yes
// unless it may be text before that.
const value = defineModel<"" | Value>("value", { required: true });
const taken = defineModel<string>("taken", { required: true });

const KINDS: Record<TakeableName["kind"], () => string> = {
  parameter: () => t("clips.kind_parameter"),
  constant: () => t("clips.kind_constant"),
  variable: () => t("clips.kind_variable"),
};

const nameLabel = (each: TakeableName): string =>
  t("clips.name_of", { name: each.name, kind: KINDS[each.kind](), type: isType(each.type) ? typeName(each.type) : each.type });
const stray = computed(() => taken.value !== "" && !props.names.some((each) => each.name === taken.value));
const range = computed(() => {
  const { min, max } = props.parameter;
  return min !== undefined && max !== undefined ? t("hardware.option_range", { min, max }) : "";
});
const optional = computed(() => props.parameter.optional === true || props.parameter.default !== undefined);
</script>

<template>
  <fieldset class="argument">
    <legend class="option-name">{{ parameter.name }}</legend>
    <label v-if="names.length > 0 || taken !== ''" class="form-field">
      <span>{{ t("clips.source") }}</span>
      <select v-model="taken" class="field" :disabled="disabled">
        <option value="">{{ t("clips.written") }}</option>
        <option v-if="stray" :value="taken">{{ t("clips.name_stray", { name: taken }) }}</option>
        <option v-for="each in names" :key="each.name" :value="each.name">{{ nameLabel(each) }}</option>
      </select>
    </label>
    <label v-if="taken === ''" class="form-field">
      <span>{{ t("values.value") }}</span>
      <select v-if="parameter.choices || parameter.type === 'boolean'" v-model="value" class="field" :disabled="disabled">
        <option value="" :disabled="!optional">{{ optional ? t("hardware.option_unset") : t("hardware.option_choose") }}</option>
        <option v-if="isStrayChoice(parameter, value)" :value="value">{{ t("hardware.option_stray", { value: String(value) }) }}</option>
        <template v-if="parameter.choices">
          <option v-for="choice in parameter.choices" :key="choice" :value="choice">{{ choice }}</option>
        </template>
        <template v-else>
          <option :value="true">{{ t("variable.true") }}</option>
          <option :value="false">{{ t("variable.false") }}</option>
        </template>
      </select>
      <input v-else-if="parameter.type === 'text'" v-model="value" class="field" type="text" :disabled="disabled">
      <input
        v-else v-model="value" class="field" type="number" :step="parameter.type === 'integer' ? 1 : 'any'"
        :placeholder="parameter.default === undefined ? undefined : String(parameter.default)" :disabled="disabled"
      >
      <span v-if="range">{{ range }}</span>
      <span v-if="optional && value === ''">{{ t("clips.argument_optional") }}</span>
      <span v-if="isOfAnotherKind(parameter, value)">{{ t("hardware.option_not_number") }}</span>
    </label>
    <p v-if="lacking" class="secondary">{{ t("clips.argument_needed") }}</p>
  </fieldset>
</template>
