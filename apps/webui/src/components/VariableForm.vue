<script setup lang="ts">
// One variable of a project, folded until it is opened: how the phone calls it, the value
// it starts with, its limits and step, whether it is kept across restarts and whether it
// is one of the settings on the Control screen. Its name and its type are not changed
// here: conditions use them. Saved with one button, as one change: limits and the initial
// value only make sense together.
import { computed, reactive, watch } from "vue";

import type { IssueBody } from "@/api/types";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import ToggleField from "@/components/ToggleField.vue";
import { t } from "@/i18n";
import {
  draftOfVariable,
  hasInitial,
  isNumeric,
  variableOperation,
  type VariableRead,
} from "@/project";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  variable: VariableRead;
  // The problems the project has at this variable now.
  problems: readonly IssueBody[];
  change: Change;
}>();

const TYPES: Record<VariableRead["type"], () => string> = {
  number: () => t("editor.type_number"),
  integer: () => t("editor.type_integer"),
  boolean: () => t("editor.type_boolean"),
  text: () => t("editor.type_text"),
};

const draft = reactive(draftOfVariable(props.variable));
const { working, saved, outcome, save } = useSaving(props.change);
// What the project has replaces what the form holds when this variable changes: after a
// change made here, or one made from another device. A change to another variable leaves
// what is being typed here alone.
watch(
  () => JSON.stringify(props.variable),
  () => Object.assign(draft, draftOfVariable(props.variable)),
);

const numeric = computed(() => isNumeric(props.variable));
// A text or a yes or no whose value to start with is none of its type is shown with the
// empty one of its type ("", No), which already differs from what the project has: Save is
// there without touching anything, and the form says why.
const initialGiven = computed(() => hasInitial(props.variable, draft));
const operation = computed(() => (initialGiven.value ? variableOperation(props.variable, draft) : null));
const able = computed(() => session.online && !working.value && operation.value !== null);
const step = computed(() => (props.variable.type === "integer" ? 1 : "any"));
const initialOn = computed({
  get: () => draft.initial === true,
  set: (on: boolean) => {
    draft.initial = on;
  },
});

async function submit(): Promise<void> {
  if (operation.value !== null) await save(operation.value);
}
</script>

<template>
  <details class="fold">
    <summary>
      <span class="row-name">{{ variable.name }}</span>
      <span v-if="variable.label" class="secondary">{{ variable.label }}</span>
      <span class="secondary">{{ TYPES[variable.type]() }}</span>
      <span v-if="problems.length > 0" class="secondary fold-problems">
        {{ t("editor.problems_count", { count: problems.length }) }}
      </span>
    </summary>
    <form class="form form-wide" @submit.prevent="submit">
      <IssueList v-if="problems.length > 0" :issues="problems" />
      <label class="form-field">
        <span>{{ t("editor.label") }}</span>
        <input v-model="draft.label" class="field" type="text" :placeholder="variable.name" :disabled="!session.online">
      </label>

      <ToggleField
        v-if="variable.type === 'boolean'" v-model="initialOn" :label="t('editor.initial')"
        :disabled="!session.online"
      />
      <label v-else class="form-field">
        <span>{{ t("editor.initial") }}</span>
        <input
          v-model="draft.initial" class="field" :type="numeric ? 'number' : 'text'" :step="step"
          :disabled="!session.online"
        >
        <span v-if="!initialGiven">{{ t("editor.initial_needed") }}</span>
      </label>
      <p v-if="variable.initial === null && initialGiven" class="secondary">
        {{ t("editor.initial_invalid") }}
      </p>

      <template v-if="numeric">
        <label class="form-field">
          <span>{{ t("editor.min") }}</span>
          <input v-model="draft.min" class="field" type="number" :step="step" :disabled="!session.online">
        </label>
        <label class="form-field">
          <span>{{ t("editor.max") }}</span>
          <input v-model="draft.max" class="field" type="number" :step="step" :disabled="!session.online">
        </label>
        <label class="form-field">
          <span>{{ t("editor.step") }}</span>
          <input v-model="draft.step" class="field" type="number" :step="step" min="0" :disabled="!session.online">
        </label>
      </template>

      <ToggleField v-model="draft.setting" :label="t('editor.setting')" :disabled="!session.online" />
      <ToggleField v-model="draft.persistent" :label="t('editor.persistent')" :disabled="!session.online" />

      <button
        class="button" type="submit" :disabled="!able"
        :aria-label="t('editor.save_of', { name: variable.name })"
      >
        {{ working ? t("editor.saving") : t("editor.save") }}
      </button>
      <SaveOutcome :saved="saved && initialGiven && operation === null" :outcome="outcome" />
    </form>
  </details>
</template>
