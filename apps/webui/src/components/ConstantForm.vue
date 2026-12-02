<script setup lang="ts">
// One constant of a project, folded until it is opened: its name, its type and its value,
// saved as one change, and the button that deletes it. As with a variable, a name that is
// another changes this constant alone: the form says who seems to write it.
import { computed, reactive, watch } from "vue";

import type { IssueBody, ProjectBody } from "@/api/types";
import DeleteAsk from "@/components/DeleteAsk.vue";
import IssueList from "@/components/IssueList.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import ValueField from "@/components/ValueField.vue";
import { t } from "@/i18n";
import { isValue, retyped, whatIs, type ConstantRead } from "@/project";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";
import { constantOperation, deleteConstant, draftOfConstant, VALUE_TYPES, writersOf } from "@/variables";
import { typeName } from "@/valueTypes";

const props = defineProps<{
  constant: ConstantRead;
  project: ProjectBody;
  // The problems the project has at this constant now.
  problems: readonly IssueBody[];
  change: Change;
}>();

const draft = reactive(draftOfConstant(props.constant));
const { working, saved, outcome, save } = useSaving(props.change);
watch(
  () => whatIs(props.constant),
  () => Object.assign(draft, draftOfConstant(props.constant)),
);
// Only a type chosen here starts the value again: one that comes from the project comes
// with its value.
const chosen = computed({
  get: () => draft.type,
  set: (to) => {
    draft.value = retyped(draft.value, draft.type, to);
    draft.type = to;
  },
});

const named = computed(() => draft.name.trim() !== "");
const valued = computed(() => isValue(draft.type, draft.value));
const operation = computed(() => (named.value && valued.value ? constantOperation(props.constant, draft) : null));
const able = computed(() => session.online && !working.value && operation.value !== null);
const renamed = computed(() => named.value && draft.name.trim() !== props.constant.name);
const writers = (): string[] => writersOf(props.project, props.constant.path, props.constant.name);
// Looked for once the name is another: not while the form is only shown.
const renameWriters = computed(() => (renamed.value ? writers() : []));

async function submit(): Promise<void> {
  if (operation.value !== null) await save(operation.value);
}
</script>

<template>
  <details class="fold">
    <summary>
      <span class="row-name">{{ constant.name }}</span>
      <span class="secondary">{{ typeName(constant.type) }}</span>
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
          <p>{{ t("values.rename_used", { name: constant.name }) }}</p>
          <ul class="paths">
            <li v-for="writer in renameWriters" :key="writer">{{ writer }}</li>
          </ul>
        </div>
        <label class="form-field">
          <span>{{ t("values.type") }}</span>
          <select v-model="chosen" class="field" :disabled="!session.online">
            <option v-for="type in VALUE_TYPES" :key="type" :value="type">{{ typeName(type) }}</option>
          </select>
          <span v-if="draft.type !== constant.type">{{ t("values.type_changed") }}</span>
        </label>
        <ValueField v-model="draft.value" :type="draft.type" :label="t('values.value')" :disabled="!session.online">
          <span v-if="!valued">{{ t("values.value_needed") }}</span>
        </ValueField>
        <!-- Shown with the empty value of its type, which already differs from what the
             project has: Save is there without touching anything, and this says why. -->
        <p v-if="constant.value === null && valued && draft.type === constant.type" class="secondary">
          {{ t("values.value_invalid") }}
        </p>
        <button
          class="button" type="submit" :disabled="!able"
          :aria-label="t('editor.save_of', { name: constant.name })"
        >
          {{ working ? t("editor.saving") : t("editor.save") }}
        </button>
        <SaveOutcome :saved="saved && named && valued && operation === null" :outcome="outcome" />
      </form>
      <DeleteAsk
        :name="constant.name" :operation="deleteConstant(constant.id)" :users="writers"
        :used="t('values.delete_used')" :change="change" :busy="working"
      />
    </div>
  </details>
</template>
