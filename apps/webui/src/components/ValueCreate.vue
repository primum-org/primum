<script setup lang="ts">
// A new variable or constant for a `.vars` file: its name, its type and the value it
// starts with or has. Its id is made here; the board says whether the name can be one. In
// a folder that has no `.vars` file yet, the file is made first, as a change of its own.
// What else a variable has (limits, label, whether it is a setting) is given once it is
// there, in its own form.
import { computed, reactive, ref } from "vue";

import AppIcon from "@/components/AppIcon.vue";
import SaveOutcome from "@/components/SaveOutcome.vue";
import ValueField from "@/components/ValueField.vue";
import { newFile } from "@/files";
import { t } from "@/i18n";
import { isValue, retyped } from "@/project";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";
import { createConstant, createVariable, emptyDraft, isComplete, VALUE_TYPES } from "@/variables";
import { typeName } from "@/valueTypes";

const props = defineProps<{
  what: "variable" | "constant";
  // The id of the `.vars` file it goes in; null where `folder` has none yet.
  file: string | null;
  folder: string;
  change: Change;
}>();

const draft = reactive(emptyDraft());
const { working, saved, outcome, save } = useSaving(props.change);
const chosen = computed({
  get: () => draft.type,
  set: (to) => {
    draft.value = retyped(draft.value, draft.type, to);
    draft.type = to;
  },
});
const able = computed(() => session.online && !working.value && isComplete(draft));
// The one last asked for was made and nothing was typed since: the form says so until then.
const fresh = ref(false);

async function submit(): Promise<void> {
  const create = props.what === "variable" ? createVariable : createConstant;
  const made = props.file === null ? newFile("variables", props.folder) : null;
  const operation = create(props.file ?? made?.id ?? "", draft);
  if (operation === null) return;
  if (made !== null) await save(made.operation);
  // The file could not be made: why is said, and nothing is put in a file that is not there.
  if (made === null || saved.value) await save(operation);
  // Made: the form is ready for another of the same type.
  if (saved.value) Object.assign(draft, emptyDraft(draft.type));
  fresh.value = saved.value;
}
</script>

<template>
  <details class="fold fold-new">
    <summary>
      <AppIcon name="u-plus" />
      <span>{{ what === "variable" ? t("values.new_variable") : t("values.new_constant") }}</span>
    </summary>
    <form class="form form-wide" @submit.prevent="submit" @input="fresh = false">
      <label class="form-field">
        <span>{{ t("values.name") }}</span>
        <input
          v-model="draft.name" class="field" type="text" autocapitalize="off" autocomplete="off"
          spellcheck="false" :disabled="!session.online"
        >
      </label>
      <label class="form-field">
        <span>{{ t("values.type") }}</span>
        <select v-model="chosen" class="field" :disabled="!session.online">
          <option v-for="type in VALUE_TYPES" :key="type" :value="type">{{ typeName(type) }}</option>
        </select>
      </label>
      <ValueField
        v-model="draft.value" :type="draft.type" :disabled="!session.online"
        :label="what === 'variable' ? t('editor.initial') : t('values.value')"
      >
        <span v-if="!isValue(draft.type, draft.value) && draft.name.trim() !== ''">{{ t("values.value_needed") }}</span>
      </ValueField>
      <button class="button" type="submit" :disabled="!able">
        {{ working ? t("files.creating") : t("files.create") }}
      </button>
      <SaveOutcome :saved="fresh" :outcome="outcome" />
    </form>
  </details>
</template>
