<script setup lang="ts">
// One variable of a project, folded until it is opened: its name and its type, how the
// phone calls it, the value it starts with, its limits and step, whether it is kept across
// restarts and whether it is one of the settings on the Control screen; and the button
// that deletes it. Saved with one button, as one change: a type goes with the value to
// start with, and limits only make sense with it. A name or a type that is another
// changes this variable alone (decision 0043), so the form says who seems to write the
// name and what the variable loses before it is saved.
import { computed, reactive, watch } from "vue";

import type { IssueBody, ProjectBody } from "@/api/types";
import DeleteAsk from "@/components/DeleteAsk.vue";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import ToggleField from "@/components/ToggleField.vue";
import ValueField from "@/components/ValueField.vue";
import { t } from "@/i18n";
import {
  draftOfVariable,
  hasInitial,
  isNumeric,
  lostWith,
  retyped,
  variableOperation,
  whatIs,
  type VariableRead,
} from "@/project";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";
import { deleteVariable, VALUE_TYPES, writersOf } from "@/variables";
import { typeName } from "@/valueTypes";

const props = defineProps<{
  variable: VariableRead;
  project: ProjectBody;
  // The problems the project has at this variable now.
  problems: readonly IssueBody[];
  change: Change;
}>();

const draft = reactive(draftOfVariable(props.variable));
const { working, saved, outcome, save } = useSaving(props.change);
// What the project has replaces what the form holds when this variable changes: after a
// change made here, or one made from another device. A change to another variable leaves
// what is being typed here alone, also one that moves this one up its list.
watch(
  () => whatIs(props.variable),
  () => Object.assign(draft, draftOfVariable(props.variable)),
);
// The type as the person chooses it: a value of the type before is none of the new one,
// unless both are numbers. Only a choice made here starts the value again: a type that
// comes from the project comes with its value.
const chosen = computed({
  get: () => draft.type,
  set: (to) => {
    draft.initial = retyped(draft.initial, draft.type, to);
    draft.type = to;
  },
});

const numeric = computed(() => isNumeric(draft.type));
const named = computed(() => draft.name.trim() !== "");
// A text or a yes or no whose value to start with is none of its type is shown with the
// empty one of its type ("", No), which already differs from what the project has: Save is
// there without touching anything, and the form says why.
const initialGiven = computed(() => hasInitial(draft));
const operation = computed(() => (initialGiven.value && named.value ? variableOperation(props.variable, draft) : null));
const able = computed(() => session.online && !working.value && operation.value !== null);
const step = computed(() => (draft.type === "integer" ? 1 : "any"));
const renamed = computed(() => named.value && draft.name.trim() !== props.variable.name);
const writers = (): string[] => writersOf(props.project, props.variable.path, props.variable.name);
// Looked for once the name is another: not while the form is only shown.
const renameWriters = computed(() => (renamed.value ? writers() : []));

async function submit(): Promise<void> {
  if (operation.value !== null) await save(operation.value);
}
</script>

<template>
  <details class="fold">
    <summary>
      <span class="row-name">{{ variable.name }}</span>
      <span v-if="variable.label" class="secondary">{{ variable.label }}</span>
      <span class="secondary">{{ typeName(variable.type) }}</span>
      <span v-if="problems.length > 0" class="secondary fold-problems">
        {{ t("editor.problems_count", { count: problems.length }) }}
      </span>
    </summary>
    <div class="form form-wide">
      <form class="form form-wide" @submit.prevent="submit">
        <IssueList v-if="problems.length > 0" :issues="problems" />
        <label class="form-field">
          <span>{{ t("values.name") }}</span>
          <input
            v-model="draft.name" class="field" type="text" autocapitalize="off" autocomplete="off"
            spellcheck="false" :disabled="!session.online"
          >
          <span v-if="!named">{{ t("values.name_needed") }}</span>
        </label>
        <div v-if="renameWriters.length > 0" class="confirm">
          <p>{{ t("values.rename_used", { name: variable.name }) }}</p>
          <ul class="paths">
            <li v-for="writer in renameWriters" :key="writer">{{ writer }}</li>
          </ul>
        </div>
        <label class="form-field">
          <span>{{ t("values.type") }}</span>
          <select v-model="chosen" class="field" :disabled="!session.online">
            <option v-for="type in VALUE_TYPES" :key="type" :value="type">{{ typeName(type) }}</option>
          </select>
          <span v-if="draft.type !== variable.type">{{ t("values.type_changed") }}</span>
        </label>
        <p v-if="lostWith(variable, draft)" class="secondary">{{ t("values.limits_lost") }}</p>

        <label class="form-field">
          <span>{{ t("editor.label") }}</span>
          <input v-model="draft.label" class="field" type="text" :placeholder="variable.name" :disabled="!session.online">
        </label>

        <ValueField v-model="draft.initial" :type="draft.type" :label="t('editor.initial')" :disabled="!session.online">
          <span v-if="!initialGiven">{{ t("editor.initial_needed") }}</span>
        </ValueField>
        <p v-if="variable.initial === null && initialGiven && draft.type === variable.type" class="secondary">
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
        <SaveOutcome :saved="saved && initialGiven && named && operation === null" :outcome="outcome" />
      </form>
      <DeleteAsk
        :name="variable.name" :operation="deleteVariable(variable.id)" :users="writers"
        :used="t('values.delete_used')" :change="change" :busy="working"
      />
    </div>
  </details>
</template>
