<script setup lang="ts">
// What is done with a whole folder: renamed or moved (its path), or deleted. There is no
// operation on a folder, so each of its files is moved or deleted in turn, each a change of
// the project: one the project refuses stops the rest, and the form says how far it got.
import { computed, ref } from "vue";

import SaveOutcome from "@/components/SaveOutcome.vue";
import { filesIn, folderDeletions, folderMoves, tidy, type FileRead } from "@/files";
import { t } from "@/i18n";
import { useSeries, type Change } from "@/saving";
import { session } from "@/session";

const props = defineProps<{
  folder: string;
  what: "move" | "delete";
  // Every file of the project: the ones inside this folder are taken from them.
  files: readonly FileRead[];
  change: Change;
  // Told once all of it is elsewhere. Not an event: by then the folder is gone, and this
  // form with it, and what is gone emits nothing.
  moved: (from: string, to: string) => void;
}>();
const emit = defineEmits<{ close: [] }>();

const to = ref(props.folder);
const series = useSeries(props.change);
const name = computed(() => `${props.folder}/`);
const inside = computed(() => filesIn(props.files, props.folder));
const moves = computed(() => folderMoves(props.files, props.folder, to.value));
const deletions = computed(() => folderDeletions(props.files, props.folder));
const fixed = computed(() => inside.value.length - deletions.value.length);
const able = computed(() => session.online && !series.working.value);
const stopped = computed(() => series.outcome.value !== null);
// Nobody knows whether the change that stopped it was made: the board did not answer.
const unknown = computed(() => series.outcome.value?.problem === "unanswered");
const progress = computed(() => ({ made: series.made.value, total: series.total.value }));

async function move(): Promise<void> {
  if (moves.value.length === 0) return;
  const from = props.folder;
  const target = tidy(to.value);
  await series.run(moves.value);
  // All of it is elsewhere: whoever was looking at it is taken along.
  if (series.outcome.value === null) props.moved(from, target);
}

async function remove(): Promise<void> {
  await series.run(deletions.value);
  if (series.outcome.value === null) emit("close");
}
</script>

<template>
  <div class="form form-wide">
    <p v-if="fixed > 0" class="secondary">{{ t("files.folder_fixed", { count: fixed }) }}</p>
    <form v-if="what === 'move'" class="form form-wide" @submit.prevent="move">
      <label class="form-field">
        <span>{{ t("folders.path") }}</span>
        <input
          v-model="to" class="field" type="text" autocapitalize="off" autocomplete="off" spellcheck="false"
          :disabled="!session.online"
        >
        <span>{{ t("folders.path_hint") }}</span>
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

    <div v-else class="confirm">
      <p>{{ t("files.folder_delete_confirm", { name, count: deletions.length }) }}</p>
      <div class="confirm-actions">
        <button class="button button-danger" type="button" :disabled="!able || deletions.length === 0" @click="remove">
          {{ series.working.value ? t("files.deleting") : t("files.delete_of", { name }) }}
        </button>
        <button class="button" type="button" :disabled="series.working.value" @click="emit('close')">
          {{ t("confirm.cancel") }}
        </button>
      </div>
    </div>

    <p v-if="stopped" class="notice notice-warning" role="status">
      <span class="notice-text">
        {{ unknown ? t("files.folder_unknown", progress) : t("files.folder_partial", progress) }}
      </span>
    </p>
    <SaveOutcome :saved="false" :outcome="series.outcome.value" />
  </div>
</template>
