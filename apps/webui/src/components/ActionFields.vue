<script setup lang="ts">
// One thing an automation does: start or stop a sequence, or set or add to a variable.
// The sequences are the project's, and the variables the ones the automation sees, as the
// board gives them; what the file names and neither has is shown as it is.
import { computed, useId } from "vue";

import type { TakeableName } from "@/api/types";
import { actionName } from "@/automationNames";
import { ACTION_KINDS, usesSequence, valueTypeOf, withKind, withVariable, type ActionDraft } from "@/automations";
import InfoHint from "@/components/InfoHint.vue";
import ValueField from "@/components/ValueField.vue";
import { t } from "@/i18n";
import type { SequenceRead } from "@/sequences";

const props = defineProps<{
  sequences: readonly SequenceRead[];
  // The constants and variables the automation sees.
  names: readonly TakeableName[];
  disabled?: boolean;
}>();
const action = defineModel<ActionDraft>({ required: true });

const kind = computed({
  get: () => action.value.action,
  set: (to) => {
    action.value = withKind(props.names, action.value, to);
  },
});
const variable = computed({
  get: () => action.value.variable,
  set: (to) => {
    action.value = withVariable(props.names, action.value, to);
  },
});
const value = computed({
  get: () => action.value.value,
  set: (to) => {
    action.value = { ...action.value, value: to };
  },
});
const sequence = computed({
  get: () => action.value.sequence,
  set: (to) => {
    action.value = { ...action.value, sequence: to };
  },
});

const adds = computed(() => action.value.action === "increment_variable");
// Only a variable is changed, and only a number is added to.
const variables = computed(() =>
  props.names.filter((each) => each.kind === "variable" && (!adds.value || each.type === "number" || each.type === "integer")),
);
const straySequence = computed(() => sequence.value !== "" && !props.sequences.some((each) => each.id === sequence.value));
const strayVariable = computed(() => variable.value !== "" && !variables.value.some((each) => each.name === variable.value));

// The name of each field that has help next to it, alone: the field is named by it, not
// by the whole label, which holds the icon and its bubble too.
const amountName = useId();
</script>

<template>
  <label class="form-field">
    <span>{{ t("automations.action") }}</span>
    <select v-model="kind" class="field" :disabled="disabled">
      <option v-for="each in ACTION_KINDS" :key="each" :value="each">{{ actionName(each) }}</option>
    </select>
  </label>
  <label v-if="usesSequence(action.action)" class="form-field">
    <span>{{ t("automations.sequence") }}</span>
    <select v-model="sequence" class="field" :disabled="disabled">
      <option value="" disabled>{{ t("automations.sequence_choose") }}</option>
      <option v-if="straySequence" :value="sequence">{{ t("sequences.block_unknown") }}</option>
      <option v-for="each in sequences" :key="each.id" :value="each.id">{{ each.name || each.path }}</option>
    </select>
  </label>
  <template v-else>
    <label class="form-field">
      <span>{{ t("automations.variable") }}</span>
      <select v-model="variable" class="field" :disabled="disabled">
        <option value="" disabled>{{ t("automations.variable_choose") }}</option>
        <option v-if="strayVariable" :value="variable">{{ t("automations.variable_stray", { name: variable }) }}</option>
        <option v-for="each in variables" :key="each.name" :value="each.name">{{ each.name }}</option>
      </select>
      <span v-if="variables.length === 0">{{ t("automations.no_variables") }}</span>
    </label>
    <label v-if="adds" class="form-field">
      <span><span :id="amountName">{{ t("automations.amount") }}</span><InfoHint :about="t('automations.amount')" :text="t('automations.amount_hint')" /></span>
      <input v-model="value" :aria-labelledby="amountName" class="field" type="number" step="any" placeholder="1" :disabled="disabled">
    </label>
    <ValueField
      v-else-if="variable !== ''" v-model="value" :type="valueTypeOf(names, action)" :label="t('values.value')"
      :disabled="disabled"
    />
  </template>
</template>
