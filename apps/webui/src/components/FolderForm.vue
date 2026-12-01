<script setup lang="ts">
// What can be done with a whole folder: renamed or moved (its path) and deleted. There is no
// operation on a folder, so each of its files is moved or deleted in turn, each a change of
// the project: one the project refuses stops the rest, and the form says how far it got.
import { computed, nextTick, ref, watch } from "vue";

import SaveOutcome from "@/components/SaveOutcome.vue";
import { filesIn, folderDeletions, folderMoves, type FileRead, type Folder } from "@/files";
import { t } from "@/i18n";
import { useSeries, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  folder: Folder;
  // Every file of the project: the ones inside this folder are taken from them.
  files: readonly FileRead[];
  change: Change;
}>();

const to = ref(props.folder.path);
const series = useSeries(props.change);
const name = computed(() => `${props.folder.name}/`);
const inside = computed(() => filesIn(props.files, props.folder.path));
const moves = computed(() => folderMoves(props.files, props.folder.path, to.value));
const deletions = computed(() => folderDeletions(props.files, props.folder.path));
const fixed = computed(() => inside.value.length - deletions.value.length);
const able = computed(() => session.online && !series.working.value);
const stopped = computed(() => series.outcome.value !== null);
// Nobody knows whether the change that stopped it was made: the board did not answer.
const unknown = computed(() => series.outcome.value?.problem === "unanswered");
const progress = computed(() => ({ made: series.made.value, total: series.total.value }));

// Deleting was asked for once, and waits for the person to say it again.
const confirming = ref(false);
const confirmButton = ref<HTMLButtonElement | null>(null);
const deleteButton = ref<HTMLButtonElement | null>(null);

// A folder is the same form while it has its path: one renamed is another, made anew.
watch(
  () => props.folder.path,
  (path) => (to.value = path),
);

async function ask(): Promise<void> {
  confirming.value = true;
  await nextTick();
  confirmButton.value?.focus();
}

async function callOff(): Promise<void> {
  confirming.value = false;
  await nextTick();
  deleteButton.value?.focus();
}

async function move(): Promise<void> {
  if (moves.value.length > 0) await series.run(moves.value);
}

async function remove(): Promise<void> {
  await series.run(deletions.value);
  confirming.value = false;
}
</script>

<template>
  <details class="fold">
    <summary>
      <span class="secondary">{{ t("files.folder_change", { name }) }}</span>
    </summary>
    <div class="form form-wide">
      <p v-if="fixed > 0" class="secondary">{{ t("files.folder_fixed", { count: fixed }) }}</p>
      <form class="form form-wide" @submit.prevent="move">
        <label class="form-field">
          <span>{{ t("files.folder") }}</span>
          <input
            v-model="to" class="field" type="text" list="file-folders" autocapitalize="off"
            autocomplete="off" spellcheck="false" :disabled="!session.online"
          >
          <span>{{ t("files.folder_each", { count: deletions.length }) }}</span>
          <span v-if="moves.length > 0">{{ t("files.folder_scope") }}</span>
        </label>
        <button
          class="button" type="submit" :disabled="!able || moves.length === 0"
          :aria-label="t('editor.save_of', { name })"
        >
          {{ series.working.value ? t("editor.saving") : t("editor.save") }}
        </button>
      </form>

      <div v-if="confirming" class="confirm">
        <p>{{ t("files.folder_delete_confirm", { name, count: deletions.length }) }}</p>
        <div class="confirm-actions">
          <button ref="confirmButton" class="button" type="button" :disabled="!able" @click="remove">
            {{ series.working.value ? t("files.deleting") : t("files.delete_of", { name }) }}
          </button>
          <button class="button" type="button" :disabled="series.working.value" @click="callOff">
            {{ t("confirm.cancel") }}
          </button>
        </div>
      </div>
      <button
        v-else ref="deleteButton" class="button" type="button" :disabled="!able || deletions.length === 0"
        :aria-label="t('files.delete_of', { name })" @click="ask"
      >
        {{ t("files.delete") }}
      </button>

      <p v-if="stopped" class="notice notice-warning" role="status">
        <span class="notice-text">
          {{ unknown ? t("files.folder_unknown", progress) : t("files.folder_partial", progress) }}
        </span>
      </p>
      <SaveOutcome :saved="false" :outcome="series.outcome.value" />
    </div>
  </details>
</template>
