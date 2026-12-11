<script setup lang="ts">
// What takes a thing that is a file of its own (a sequence, an event, a schedule, an
// automation) to another folder: one change, the path of its file. Its name stays.
import { computed, inject, ref, watch } from "vue";

import type { ProjectBody } from "@/api/types";
import SaveOutcome from "@/components/SaveOutcome.vue";
import { filesOf, folderOf, folderRows, FOLDERS, foldersOf, moveOperation, ROOT } from "@/files";
import { t } from "@/i18n";
import { useSaving, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  // The path of its file and the name a person reads.
  path: string;
  name: string;
  project: ProjectBody;
  change: Change;
}>();

const to = ref(folderOf(props.path));
const { working, outcome, save } = useSaving(props.change);
// Where the file is replaces what was chosen when it changes, here or from another device.
watch(
  () => props.path,
  (path) => (to.value = folderOf(path)),
);

const file = computed(() => filesOf(props.project).find((each) => each.path === props.path) ?? null);
// The folders whoever shows the project offers, which may have one with nothing in it yet.
const offered = inject(FOLDERS, null);
const rows = computed(() => folderRows(offered?.value ?? foldersOf(filesOf(props.project))));
const operation = computed(() => (file.value === null ? null : moveOperation(file.value, to.value)));
const able = computed(() => session.online && !working.value && operation.value !== null);
const labelOf = (path: string): string => (path === ROOT ? t("folders.project") : path.split("/").join(" / "));

async function submit(): Promise<void> {
  if (operation.value !== null) await save(operation.value);
}
</script>

<template>
  <details class="fold">
    <summary>
      <span class="secondary">{{ t("folders.move_other") }}</span>
    </summary>
    <form class="form form-wide" @submit.prevent="submit">
      <label class="form-field">
        <span>{{ t("folders.move_to") }}</span>
        <select v-model="to" class="field" :disabled="!session.online">
          <option v-for="row in rows" :key="row.path" :value="row.path">{{ labelOf(row.path) }}</option>
        </select>
        <span v-if="operation">{{ t("files.folder_scope") }}</span>
      </label>
      <button class="button" type="submit" :disabled="!able" :aria-label="t('folders.move', { name })">
        {{ working ? t("editor.saving") : t("folders.move_button") }}
      </button>
      <SaveOutcome :saved="false" :outcome="outcome" />
    </form>
  </details>
</template>
